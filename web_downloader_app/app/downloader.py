from __future__ import annotations

import os
import re
from typing import Callable
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, UnicodeDammit

from app.models import DownloadTask
from app.parser import extract_resources
from app.storage import (
    get_assets_dir,
    get_site_dir,
    save_file,
    save_text_file,
    unique_html_path,
)
from app.utils import guess_resource_type, make_resource_filename

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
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


def _decode_response_text(response: httpx.Response) -> str:
    preferred_encodings = [response.encoding] if response.encoding else []
    decoded = UnicodeDammit(response.content, preferred_encodings).unicode_markup
    if decoded is not None:
        return decoded
    return response.content.decode(response.encoding or "utf-8", errors="replace")


def _fetch_html(client: httpx.Client, url: str) -> tuple[str, str]:
    response = client.get(url)
    response.raise_for_status()
    return _decode_response_text(response), str(response.url)


def _to_relative_path(target_path, base_path) -> str:
    return os.path.relpath(target_path, start=base_path).replace("\\", "/")


def _download_resource(
    client: httpx.Client,
    resource_url: str,
    site_dir,
    log_callback: Callable[[str], None],
    cache: dict[str, str],
) -> str:
    cached_path = cache.get(resource_url)
    if cached_path:
        return cached_path

    response = client.get(resource_url)
    response.raise_for_status()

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
        local_path = _download_resource(client, absolute_url, site_dir, log_callback, cache)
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
            local_path = _download_resource(client, absolute_url, site_dir, log_callback, cache)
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
        html, final_url = _fetch_html(client, task.url)
    progress_callback(40)

    site_dir = get_site_dir(task.output_dir, final_url)
    output_path = unique_html_path(site_dir, "index.html")
    save_text_file(output_path, html)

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
        html, final_url = _fetch_html(client, task.url)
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
                    client, resource_url, site_dir, log_callback, cache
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
        save_text_file(output_path, str(soup))

    progress_callback(100)
    log_callback(f"Saved page: {output_path}")
