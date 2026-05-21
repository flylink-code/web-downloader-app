from __future__ import annotations

from enum import Enum

from PySide6.QtCore import QLocale, QSettings

from app.models import DownloadMode, DownloadStatus


class Language(str, Enum):
    EN = "en"
    ZH = "zh"


TEXTS: dict[Language, dict[str, str]] = {
    Language.EN: {
        "app_title": "Webpage Downloader",
        "url": "URL",
        "directory": "Directory",
        "cookie": "Cookie",
        "url_placeholder": "Enter URL, e.g. https://example.com",
        "dir_placeholder": "Select output directory",
        "cookie_placeholder": "Optional Cookie header, e.g. z_c0=...; d_c0=...",
        "browse": "Browse",
        "start": "Start",
        "load_browser_cookies": "Load Browser Cookies",
        "interactive_fallback": "Interactive browser fallback",
        "language": "Language",
        "lang_en": "English",
        "lang_zh": "中文",
        "col_task_id": "Task ID",
        "col_url": "URL",
        "col_output_dir": "Output Dir",
        "col_mode": "Mode",
        "col_status": "Status",
        "col_progress": "Progress",
        "col_created_at": "Created At",
        "col_error": "Error",
        "status_idle": "Idle",
        "status_running": "Running",
        "status_completed": "Completed",
        "status_failed": "Failed",
        "status_waiting": "Waiting",
        "status_success": "Success",
        "status_canceled": "Canceled",
        "stats": "Tasks: {total} | Success: {success} | Failed: {failed}",
        "loaded_cookies_from": "Loaded cookies from {browser}",
        "choose_directory": "Choose output directory",
        "url_error": "URL Error",
        "cookie_error": "Cookie Error",
        "directory_error": "Directory Error",
        "directory_empty": "Output directory cannot be empty",
        "directory_create_failed": "Cannot create directory: {error}",
        "download_complete": "Download Complete",
        "download_complete_message": (
            "Download completed successfully.\n\nOpen download directory?\n{path}"
        ),
        "yes": "Yes",
        "no": "No",
        "mode_html_only": "HTML only",
        "mode_html_with_assets": "HTML + assets",
        "mode_rendered_html": "Rendered HTML",
    },
    Language.ZH: {
        "app_title": "网页下载工具",
        "url": "网址",
        "directory": "目录",
        "cookie": "Cookie",
        "url_placeholder": "输入网址，例如 https://example.com",
        "dir_placeholder": "选择保存目录",
        "cookie_placeholder": "可选 Cookie 头，例如 z_c0=...; d_c0=...",
        "browse": "浏览",
        "start": "开始",
        "load_browser_cookies": "加载浏览器 Cookie",
        "interactive_fallback": "交互式浏览器回退",
        "language": "语言",
        "lang_en": "English",
        "lang_zh": "中文",
        "col_task_id": "任务 ID",
        "col_url": "网址",
        "col_output_dir": "输出目录",
        "col_mode": "模式",
        "col_status": "状态",
        "col_progress": "进度",
        "col_created_at": "创建时间",
        "col_error": "错误",
        "status_idle": "空闲",
        "status_running": "运行中",
        "status_completed": "已完成",
        "status_failed": "失败",
        "status_waiting": "等待中",
        "status_success": "成功",
        "status_canceled": "已取消",
        "stats": "任务: {total} | 成功: {success} | 失败: {failed}",
        "loaded_cookies_from": "已从 {browser} 加载 Cookie",
        "choose_directory": "选择输出目录",
        "url_error": "网址错误",
        "cookie_error": "Cookie 错误",
        "directory_error": "目录错误",
        "directory_empty": "输出目录不能为空",
        "directory_create_failed": "无法创建目录: {error}",
        "download_complete": "下载完成",
        "download_complete_message": "下载已成功完成。\n\n是否打开下载目录？\n{path}",
        "yes": "是",
        "no": "否",
        "mode_html_only": "仅 HTML",
        "mode_html_with_assets": "HTML + 资源",
        "mode_rendered_html": "渲染后 HTML",
    },
}

_STATUS_KEYS = {
    DownloadStatus.PENDING: "status_waiting",
    DownloadStatus.RUNNING: "status_running",
    DownloadStatus.SUCCESS: "status_success",
    DownloadStatus.FAILED: "status_failed",
    DownloadStatus.CANCELED: "status_canceled",
}

_MODE_KEYS = {
    DownloadMode.HTML_ONLY: "mode_html_only",
    DownloadMode.HTML_WITH_ASSETS: "mode_html_with_assets",
    DownloadMode.RENDERED_HTML: "mode_rendered_html",
}

_SETTINGS_ORG = "WebpageDownloader"
_SETTINGS_APP = "WebpageDownloader"
_SETTINGS_LANG = "language"


def default_language() -> Language:
    locale = QLocale.system().name().lower()
    if locale.startswith("zh"):
        return Language.ZH
    return Language.EN


def load_saved_language() -> Language:
    settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    raw = settings.value(_SETTINGS_LANG, "")
    if raw == Language.ZH.value:
        return Language.ZH
    if raw == Language.EN.value:
        return Language.EN
    return default_language()


def save_language(language: Language) -> None:
    settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    settings.setValue(_SETTINGS_LANG, language.value)


class I18n:
    def __init__(self, language: Language | None = None) -> None:
        self.language = language or load_saved_language()

    def t(self, key: str, **kwargs: str) -> str:
        text = TEXTS[self.language].get(key) or TEXTS[Language.EN].get(key) or key
        return text.format(**kwargs) if kwargs else text

    def status(self, status: DownloadStatus) -> str:
        return self.t(_STATUS_KEYS[status])

    def mode(self, mode: DownloadMode) -> str:
        return self.t(_MODE_KEYS[mode])
