from __future__ import annotations

import json
from typing import Callable
from urllib.parse import urlparse

from app.models import DownloadTask
from app.storage import get_site_dir, save_text_file, unique_html_path
from app.utils import sanitize_html_for_offline

DEFAULT_BROWSER_HEADERS = {
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,"
        "image/apng,*/*;q=0.8"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Upgrade-Insecure-Requests": "1",
}
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
STEALTH_INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'platform', { get: () => 'Win32' });
Object.defineProperty(navigator, 'language', { get: () => 'zh-CN' });
Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en-US', 'en'] });
window.chrome = window.chrome || { runtime: {} };
"""

LOGIN_DISMISS_SELECTORS = [
    "button[aria-label*='关闭']",
    "button[aria-label*='close']",
    "[role='button'][aria-label*='关闭']",
    ".Modal-closeButton",
    ".signFlowModal button[aria-label*='关闭']",
]


def _extract_antibot_message(text: str, final_url: str) -> str | None:
    normalized = (text or "").strip()
    if not normalized:
        return None

    host = urlparse(final_url).netloc or "the target site"
    lowered = normalized.lower()

    if normalized.startswith("{") and normalized.endswith("}"):
        try:
            payload = json.loads(normalized)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                code = error.get("code")
                message = str(error.get("message", "")).strip()
                if code in (403, 40362) or "请求存在异常" in message:
                    return (
                        f"{host} blocked automated access"
                        + (f" ({message})" if message else "")
                    )

    if "请求存在异常" in normalized and "知乎小管家" in normalized:
        return f"{host} blocked automated access ({normalized[:120]})"

    if "/account/unhuman" in final_url:
        return f"{host} redirected to an anti-bot verification page"

    if "安全验证 - 知乎" in normalized or "请您登录后查看更多专业优质内容" in normalized:
        return f"{host} returned a verification or login wall instead of the article"

    if "unhuman" in lowered and "sign" in lowered:
        return f"{host} returned a verification page instead of the article"

    return None


def fetch_rendered_page(
    url: str,
    cookie_header: str = "",
    interactive_fallback: bool = False,
    log_callback: Callable[[str], None] | None = None,
) -> tuple[str, str, dict[str, str]]:
    def log(message: str) -> None:
        if log_callback is not None:
            log_callback(message)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Browser fallback requires Playwright. Install it with: pip install playwright && playwright install chromium"
        ) from exc

    def dismiss_login_prompts(page) -> None:
        dismissed = False
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass

        for selector in LOGIN_DISMISS_SELECTORS:
            try:
                locator = page.locator(selector).first
                if locator.count() < 1:
                    continue
                if not locator.is_visible():
                    continue
                locator.click(timeout=1500)
                dismissed = True
                break
            except Exception:
                continue

        if dismissed:
            log("Dismissed visible login modal")
            try:
                page.wait_for_timeout(600)
            except Exception:
                pass

    def launch_browser(play, *, headless: bool):
        launch_options = {
            "headless": headless,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-first-run",
                "--no-default-browser-check",
            ],
        }
        for channel in ("msedge", "chrome", None):
            try:
                if channel is None:
                    return play.chromium.launch(**launch_options)
                return play.chromium.launch(channel=channel, **launch_options)
            except Exception:
                continue
        return play.chromium.launch(**launch_options)

    def create_context(browser):
        return browser.new_context(
            user_agent=DEFAULT_USER_AGENT,
            locale="zh-CN",
            extra_http_headers=DEFAULT_BROWSER_HEADERS,
            viewport={"width": 1440, "height": 900},
            screen={"width": 1440, "height": 900},
            color_scheme="light",
            timezone_id="Asia/Shanghai",
        )

    def apply_cookie_header(context) -> None:
        if not cookie_header.strip():
            return

        from app.utils import parse_cookie_header

        parsed_url = urlparse(url)
        context.add_cookies(
            [
                {
                    "name": name,
                    "value": value,
                    "domain": parsed_url.hostname or "",
                    "path": "/",
                    "httpOnly": False,
                    "secure": parsed_url.scheme == "https",
                }
                for name, value in parse_cookie_header(cookie_header).items()
                if parsed_url.hostname
            ]
        )
        log("Loaded cookies into browser context")

    def capture_page(context, *, allow_manual_assist: bool) -> tuple[str, str, dict[str, str]]:
        page = context.new_page()
        page.goto(url, wait_until="networkidle", timeout=60000)
        dismiss_login_prompts(page)

        if allow_manual_assist:
            log(
                "Headless fallback was blocked. An interactive browser window is open now; "
                "close the login popup or complete verification within 90 seconds."
            )
            for _ in range(90):
                dismiss_login_prompts(page)
                try:
                    page.wait_for_timeout(1000)
                except Exception:
                    pass
                body_text = page.locator("body").inner_text(timeout=5000)
                html = page.content()
                final_url = page.url
                detection_text = f"{body_text}\n{html}"
                blocked_message = _extract_antibot_message(detection_text, final_url)
                if not blocked_message:
                    cookies = {
                        item["name"]: item["value"]
                        for item in context.cookies()
                        if item.get("name")
                    }
                    log(f"Interactive browser captured {len(cookies)} cookies")
                    return html, final_url, cookies
            raise RuntimeError(
                "Interactive browser fallback timed out before the page became readable"
            )

        body_text = page.locator("body").inner_text(timeout=5000)
        html = page.content()
        final_url = page.url
        detection_text = f"{body_text}\n{html}"
        blocked_message = _extract_antibot_message(detection_text, final_url)
        if blocked_message:
            raise RuntimeError(
                f"{blocked_message}. This page likely requires a logged-in browser session or manual verification."
            )
        cookies = {
            item["name"]: item["value"]
            for item in context.cookies()
            if item.get("name")
        }
        log(f"Browser fallback captured {len(cookies)} cookies")
        return html, final_url, cookies

    try:
        with sync_playwright() as play:
            browser = launch_browser(play, headless=True)
            try:
                context = create_context(browser)
                context.add_init_script(STEALTH_INIT_SCRIPT)
                apply_cookie_header(context)
                try:
                    return capture_page(context, allow_manual_assist=False)
                except RuntimeError:
                    if not interactive_fallback:
                        raise
                    log("Retrying with interactive browser fallback")
            finally:
                browser.close()

            browser = launch_browser(play, headless=False)
            try:
                context = create_context(browser)
                context.add_init_script(STEALTH_INIT_SCRIPT)
                apply_cookie_header(context)
                return capture_page(context, allow_manual_assist=True)
            finally:
                browser.close()
    except Exception as exc:
        message = str(exc)
        if "Executable doesn't exist" in message or "browserType.launch" in message:
            raise RuntimeError(
                "Browser fallback requires Playwright Chromium. Run: playwright install chromium"
            ) from exc
        raise


def download_rendered_html(
    task: DownloadTask,
    progress_callback: Callable[[int], None],
    log_callback: Callable[[str], None],
) -> None:
    progress_callback(0)
    log_callback(f"Start rendered download: {task.url}")
    progress_callback(20)

    html, final_url, _cookies = fetch_rendered_page(
        task.url, task.cookie_header, task.interactive_fallback, log_callback
    )
    progress_callback(70)

    site_dir = get_site_dir(task.output_dir, final_url)
    output_path = unique_html_path(site_dir, "rendered.html")
    save_text_file(output_path, sanitize_html_for_offline(html, final_url))
    task.saved_dir = str(site_dir)
    progress_callback(100)
    log_callback(f"Saved rendered HTML: {output_path}")
