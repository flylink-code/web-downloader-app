from __future__ import annotations

import json
import os
import re
from typing import Callable
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, UnicodeDammit

from app.models import DownloadTask
from app.parser import extract_resources
from app.renderer import DEFAULT_BROWSER_HEADERS, DEFAULT_USER_AGENT, fetch_rendered_page
from app.storage import (
    get_assets_dir,
    get_site_dir,
    save_file,
    save_text_file,
    unique_html_path,
)
from app.utils import (
    guess_resource_type,
    make_resource_filename,
    parse_cookie_header,
    sanitize_html_for_offline,
)

HEADERS = {
    **DEFAULT_BROWSER_HEADERS,
    "User-Agent": DEFAULT_USER_AGENT,
}
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
CSS_URL_PATTERN = re.compile(
    r"url\(\s*(?P<quote>['\"]?)(?P<url>[^)\"']+)(?P=quote)\s*\)",
    re.IGNORECASE,
)
HTML_URL_ATTRIBUTES = ("href", "src")
SRCSET_TAGS = ("img", "source")


def _build_client() -> httpx.Client:
    return httpx.Client(headers=HEADERS, timeout=TIMEOUT, follow_redirects=True)


def _apply_cookie_header(client: httpx.Client, cookie_header: str, url: str) -> None:
    if not cookie_header.strip():
        return

    parsed_url = urlparse(url)
    domain = parsed_url.hostname or ""
    for name, value in parse_cookie_header(cookie_header).items():
        client.cookies.set(name, value, domain=domain or None, path="/")


def _origin_from_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _sec_fetch_site(request_url: str, referer_url: str | None) -> str:
    if not referer_url:
        return "none"
    if _origin_from_url(request_url) == _origin_from_url(referer_url):
        return "same-origin"
    return "cross-site"


def _request_headers(
    request_url: str,
    referer_url: str | None = None,
    *,
    is_document: bool = False,
) -> dict[str, str]:
    headers = dict(HEADERS)
    referer = referer_url or _origin_from_url(request_url)
    if referer_url or not is_document:
        headers["Referer"] = referer
    headers["Sec-Fetch-Dest"] = "document" if is_document else "empty"
    headers["Sec-Fetch-Mode"] = "navigate" if is_document else "no-cors"
    headers["Sec-Fetch-Site"] = "none" if is_document else _sec_fetch_site(
        request_url, referer_url
    )
    if is_document:
        headers["Sec-Fetch-User"] = "?1"
    return headers


def _decode_response_text(response: httpx.Response) -> str:
    preferred_encodings = [response.encoding] if response.encoding else []
    decoded = UnicodeDammit(response.content, preferred_encodings).unicode_markup
    if decoded is not None:
        return decoded
    return response.content.decode(response.encoding or "utf-8", errors="replace")


def _extract_blocked_html_message(html_text: str, final_url: str) -> str | None:
    normalized = (html_text or "").strip()
    if not normalized:
        return None

    host = urlparse(final_url).netloc or "the target site"
    lowered = normalized.lower()

    if "/account/unhuman" in final_url:
        return f"{host} redirected to an anti-bot verification page"

    if "安全验证 - 知乎" in normalized or "请您登录后查看更多专业优质内容" in normalized:
        return f"{host} returned a verification or login wall instead of the article"

    if "unhuman" in lowered and "signin" in lowered:
        return f"{host} returned a verification page instead of the article"

    return None


def _extract_antibot_message(response: httpx.Response) -> str | None:
    content_type = (response.headers.get("content-type") or "").lower()
    if "json" not in content_type:
        return None

    try:
        payload = response.json()
    except json.JSONDecodeError:
        return None

    if not isinstance(payload, dict):
        return None

    error = payload.get("error")
    if not isinstance(error, dict):
        return None

    code = error.get("code")
    message = str(error.get("message", "")).strip()
    if code in (403, 40362) or "请求存在异常" in message:
        host = urlparse(str(response.url)).netloc or "the target site"
        return f"{host} returned anti-bot response" + (f" ({message})" if message else "")
    return None


def _fetch_html(
    client: httpx.Client,
    url: str,
    cookie_header: str,
    interactive_fallback: bool,
    log_callback: Callable[[str], None],
) -> tuple[str, str, dict[str, str]]:
    try:
        response = client.get(url, headers=_request_headers(url, is_document=True))
        response.raise_for_status()
        html = _decode_response_text(response)
        blocked_message = _extract_antibot_message(response)
        if blocked_message:
            raise RuntimeError(
                f"{blocked_message}. The page likely requires a logged-in browser session or manual verification."
            )
        blocked_html_message = _extract_blocked_html_message(html, str(response.url))
        if blocked_html_message:
            raise RuntimeError(
                f"{blocked_html_message}. The page likely requires a logged-in browser session or manual verification."
            )
        return html, str(response.url), {}
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code != 403:
            raise

        log_callback(f"Received 403 for initial HTML, retrying with browser fallback: {url}")
        try:
            html, final_url, cookies = fetch_rendered_page(
                url, cookie_header, interactive_fallback, log_callback
            )
        except RuntimeError as fallback_error:
            raise RuntimeError(
                "The site rejected direct access with HTTP 403, and browser fallback is unavailable. "
                f"{fallback_error}"
            ) from fallback_error
        if cookies:
            client.cookies.update(cookies)
        return html, final_url, cookies


def _to_relative_path(target_path, base_path) -> str:
    return os.path.relpath(target_path, start=base_path).replace("\\", "/")


def _download_resource(
    client: httpx.Client,
    resource_url: str,
    page_url: str,
    site_dir,
    log_callback: Callable[[str], None],
    cache: dict[str, str],
) -> str:
    cached_path = cache.get(resource_url)
    if cached_path:
        return cached_path

    response = client.get(resource_url, headers=_request_headers(resource_url, page_url))
    response.raise_for_status()
    blocked_message = _extract_antibot_message(response)
    if blocked_message:
        raise RuntimeError(blocked_message)

    final_url = str(response.url)
    resource_type = guess_resource_type(
        final_url, response.headers.get("content-type", "")
    )
    filename = make_resource_filename(final_url)
    local_path = get_assets_dir(site_dir, resource_type) / filename

    cache[resource_url] = str(local_path)
    cache[final_url] = str(local_path)

    if resource_type == "css":
        css_text = _decode_response_text(response)
        rewritten_css = _rewrite_css_urls(
            css_text, final_url, site_dir, local_path, client, log_callback, cache
        )
        save_text_file(local_path, rewritten_css)
    else:
        save_file(local_path, response.content)

    return str(local_path)


def _rewrite_css_reference(
    raw_url: str,
    base_url: str,
    site_dir,
    css_path,
    client: httpx.Client,
    log_callback: Callable[[str], None],
    cache: dict[str, str],
) -> str:
    value = raw_url.strip()
    if not value or value.startswith(("data:", "javascript:", "#")):
        return raw_url

    absolute_url = urljoin(base_url, value)
    if urlparse(absolute_url).scheme not in ("http", "https"):
        return raw_url

    try:
        local_path = _download_resource(
            client, absolute_url, base_url, site_dir, log_callback, cache
        )
        return _to_relative_path(local_path, css_path.parent)
    except Exception as exc:
        log_callback(f"Skip failed CSS asset: {absolute_url} ({exc})")
        return absolute_url


def _rewrite_css_urls(
    css_text: str,
    css_url: str,
    site_dir,
    css_path,
    client: httpx.Client,
    log_callback: Callable[[str], None],
    cache: dict[str, str],
) -> str:
    def replace_import_url(match: re.Match[str]) -> str:
        original = match.group(0)
        rewritten_url = _rewrite_css_reference(
            match.group("url"), css_url, site_dir, css_path, client, log_callback, cache
        )
        return original.replace(match.group("url"), rewritten_url, 1)

    def replace_import_string(match: re.Match[str]) -> str:
        original = match.group(0)
        rewritten_url = _rewrite_css_reference(
            match.group("url"), css_url, site_dir, css_path, client, log_callback, cache
        )
        return original.replace(match.group("url"), rewritten_url, 1)

    def replace_url(match: re.Match[str]) -> str:
        original = match.group(0)
        rewritten_url = _rewrite_css_reference(
            match.group("url"), css_url, site_dir, css_path, client, log_callback, cache
        )
        return original.replace(match.group("url"), rewritten_url, 1)

    rewritten = re.sub(
        r"@import\s+url\(\s*(?P<quote>['\"]?)(?P<url>[^)\"']+)(?P=quote)\s*\)",
        replace_import_url,
        css_text,
        flags=re.IGNORECASE,
    )
    rewritten = re.sub(
        r"@import\s+(?P<quote>['\"])(?P<url>.+?)(?P=quote)",
        replace_import_string,
        rewritten,
        flags=re.IGNORECASE,
    )
    return CSS_URL_PATTERN.sub(replace_url, rewritten)


def _rewrite_srcset_value(
    srcset: str,
    base_url: str,
    site_dir,
    client: httpx.Client,
    log_callback: Callable[[str], None],
    cache: dict[str, str],
) -> str:
    candidates: list[str] = []

    for chunk in srcset.split(","):
        candidate = chunk.strip()
        if not candidate:
            continue

        parts = candidate.split()
        raw_url = parts[0]
        descriptor = " ".join(parts[1:])
        absolute_url = urljoin(base_url, raw_url)

        if urlparse(absolute_url).scheme not in ("http", "https"):
            candidates.append(candidate)
            continue

        try:
            local_path = _download_resource(
                client, absolute_url, base_url, site_dir, log_callback, cache
            )
            rewritten = _to_relative_path(local_path, site_dir)
            if descriptor:
                rewritten = f"{rewritten} {descriptor}"
            candidates.append(rewritten)
        except Exception as exc:
            log_callback(f"Skip failed srcset resource: {absolute_url} ({exc})")
            candidates.append(candidate)

    return ", ".join(candidates)


def _rewrite_srcset_attributes(
    soup: BeautifulSoup,
    base_url: str,
    site_dir,
    client: httpx.Client,
    log_callback: Callable[[str], None],
    cache: dict[str, str],
) -> None:
    for tag_name in SRCSET_TAGS:
        for tag in soup.find_all(tag_name):
            raw_srcset = (tag.get("srcset") or "").strip()
            if not raw_srcset:
                continue

            tag["srcset"] = _rewrite_srcset_value(
                raw_srcset, base_url, site_dir, client, log_callback, cache
            )


def _absolutize_remaining_links(soup: BeautifulSoup, base_url: str) -> None:
    for tag in soup.find_all(True):
        for attr in HTML_URL_ATTRIBUTES:
            raw_url = (tag.get(attr) or "").strip()
            if not raw_url or raw_url.startswith(
                ("#", "data:", "javascript:", "mailto:", "tel:")
            ):
                continue

            parsed = urlparse(raw_url)
            if parsed.scheme in ("http", "https"):
                continue

            if raw_url.startswith(("assets/", "./assets/", "../assets/")):
                continue

            tag[attr] = urljoin(base_url, raw_url)


def download_html_only(
    task: DownloadTask,
    progress_callback: Callable[[int], None],
    log_callback: Callable[[str], None],
) -> None:
    progress_callback(0)
    log_callback(f"Start downloading HTML: {task.url}")
    with _build_client() as client:
        _apply_cookie_header(client, task.cookie_header, task.url)
        if task.cookie_header:
            log_callback("Loaded user-provided cookies into HTTP session")
        html, final_url, _cookies = _fetch_html(
            client,
            task.url,
            task.cookie_header,
            task.interactive_fallback,
            log_callback,
        )
    progress_callback(40)

    site_dir = get_site_dir(task.output_dir, final_url)
    output_path = unique_html_path(site_dir, "index.html")
    save_text_file(output_path, sanitize_html_for_offline(html, final_url))
    task.saved_dir = str(site_dir)

    progress_callback(100)
    log_callback(f"Saved HTML: {output_path}")


def download_html_with_assets(
    task: DownloadTask,
    progress_callback: Callable[[int], None],
    log_callback: Callable[[str], None],
) -> None:
    progress_callback(0)
    log_callback(f"Start downloading page and assets: {task.url}")

    with _build_client() as client:
        _apply_cookie_header(client, task.cookie_header, task.url)
        if task.cookie_header:
            log_callback("Loaded user-provided cookies into HTTP session")
        html, final_url, _cookies = _fetch_html(
            client,
            task.url,
            task.cookie_header,
            task.interactive_fallback,
            log_callback,
        )
        progress_callback(40)

        soup = BeautifulSoup(html, "lxml")
        resources = extract_resources(soup, final_url)
        log_callback(f"Found {len(resources)} resources")
        progress_callback(50)

        site_dir = get_site_dir(task.output_dir, final_url)
        cache: dict[str, str] = {}
        total = len(resources)

        for index, item in enumerate(resources, start=1):
            resource_url = item["url"]
            try:
                local_path = _download_resource(
                    client, resource_url, final_url, site_dir, log_callback, cache
                )
                item["tag"][item["attr"]] = _to_relative_path(local_path, site_dir)
            except Exception as exc:
                log_callback(f"Skip failed resource: {resource_url} ({exc})")

            progress_callback(50 + int((index / max(total, 1)) * 45))

        _rewrite_srcset_attributes(
            soup, final_url, site_dir, client, log_callback, cache
        )
        _absolutize_remaining_links(soup, final_url)
        output_path = unique_html_path(site_dir, "index.html")
        save_text_file(output_path, sanitize_html_for_offline(str(soup), final_url))
        task.saved_dir = str(site_dir)

    progress_callback(100)
    log_callback(f"Saved page: {output_path}")
