from __future__ import annotations

from typing import Callable

from app.models import DownloadTask
from app.storage import get_site_dir, save_text_file, unique_html_path


def download_rendered_html(
    task: DownloadTask,
    progress_callback: Callable[[int], None],
    log_callback: Callable[[str], None],
) -> None:
    progress_callback(0)
    log_callback(f"Start rendered download: {task.url}")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run: pip install playwright && playwright install chromium"
        ) from exc

    with sync_playwright() as play:
        progress_callback(20)
        browser = play.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(task.url, wait_until="networkidle", timeout=60000)
            progress_callback(70)
            html = page.content()
            final_url = page.url
        finally:
            browser.close()

    site_dir = get_site_dir(task.output_dir, final_url)
    output_path = unique_html_path(site_dir, "rendered.html")
    save_text_file(output_path, html)
    progress_callback(100)
    log_callback(f"Saved rendered HTML: {output_path}")
