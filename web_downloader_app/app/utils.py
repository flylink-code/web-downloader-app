import hashlib
import re
from pathlib import PurePosixPath
from urllib.parse import urlparse

from bs4 import BeautifulSoup

INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|]')

EXT_TO_TYPE = {
    ".css": "css",
    ".js": "js",
    ".mjs": "js",
    ".png": "images",
    ".jpg": "images",
    ".jpeg": "images",
    ".gif": "images",
    ".webp": "images",
    ".svg": "images",
    ".ico": "images",
    ".bmp": "images",
    ".avif": "images",
    ".woff": "fonts",
    ".woff2": "fonts",
    ".ttf": "fonts",
    ".otf": "fonts",
    ".eot": "fonts",
    ".mp4": "media",
    ".webm": "media",
    ".ogg": "media",
    ".mp3": "media",
    ".wav": "media",
    ".mov": "media",
}
PASSIVE_LINK_RELS = {
    "alternate",
    "canonical",
    "dns-prefetch",
    "manifest",
    "modulepreload",
    "preconnect",
    "prefetch",
    "preload",
    "search",
}
OFFLINE_READING_STYLE = """
<style id="offline-reading-style">
html, body {
  margin: 0;
  padding: 0;
  background: #f5f7fb;
  color: #1f2937;
}
body {
  font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  line-height: 1.75;
}
img {
  max-width: 100%;
  height: auto;
}
a {
  color: #1d4ed8;
}
.offline-reading-shell {
  max-width: 820px;
  margin: 32px auto 64px;
  padding: 40px 48px;
  background: #ffffff;
  border-radius: 20px;
  box-shadow: 0 18px 48px rgba(15, 23, 42, 0.08);
}
.offline-reading-shell .Post-Title,
.offline-reading-shell h1.Post-Title,
.offline-reading-shell .ContentItem-title,
.offline-reading-shell .ArticleItem-Title {
  font-size: 34px !important;
  line-height: 1.25 !important;
  margin-bottom: 20px !important;
}
.offline-reading-shell .Post-RichText,
.offline-reading-shell .RichText,
.offline-reading-shell .RichText.ztext {
  font-size: 17px !important;
  line-height: 1.9 !important;
}
.offline-reading-shell .Post-RichText img,
.offline-reading-shell .RichText img,
.offline-reading-shell figure img {
  border-radius: 14px;
  display: block;
  margin: 20px auto;
}
.offline-reading-shell .Post-Header,
.offline-reading-shell .ContentItem-meta {
  margin-bottom: 24px;
}
.offline-reading-shell .AuthorInfo,
.offline-reading-shell .AuthorCard,
.offline-reading-shell .Post-HeaderAuthor {
  border-radius: 14px;
  background: #f8fafc;
  padding: 16px 18px;
}
@media (max-width: 900px) {
  .offline-reading-shell {
    margin: 0;
    padding: 20px 16px 40px;
    border-radius: 0;
    box-shadow: none;
  }
  .offline-reading-shell .Post-Title,
  .offline-reading-shell h1.Post-Title,
  .offline-reading-shell .ContentItem-title,
  .offline-reading-shell .ArticleItem-Title {
    font-size: 28px !important;
  }
}
</style>
"""
ZHIHU_REMOVE_SELECTORS = [
    "header",
    ".AppHeader",
    ".Sticky",
    ".Post-Row-Content-right",
    ".Post-Sub",
    ".Recommendations-Main",
    ".HotSearchCard",
    ".CornerButtons",
    ".CornerAnimayedFlex",
    ".Comments-container",
    ".CommentListV2",
    ".CommentsV2",
    ".CommentsV2-footer",
    ".CommentEditorV2",
    ".TopstoryMain",
    ".Editable-languageSuggestions",
    "#_scroll-padding-polyfill_",
]


def normalize_url(url: str) -> str:
    value = url.strip()
    if not value:
        raise ValueError("URL cannot be empty")
    if not value.startswith(("http://", "https://")):
        value = f"https://{value}"
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid URL: {url}")
    return value


def parse_cookie_header(cookie_header: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for chunk in cookie_header.split(";"):
        item = chunk.strip()
        if not item or "=" not in item:
            continue
        name, value = item.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not name:
            continue
        cookies[name] = value
    return cookies


def load_browser_cookie_header(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if not host:
        raise ValueError("URL host is empty")

    try:
        import browser_cookie3
    except ImportError as exc:
        raise RuntimeError(
            "browser-cookie3 is not installed. Run: pip install -r web_downloader_app/requirements.txt"
        ) from exc

    loaders = [
        ("Edge", browser_cookie3.edge),
        ("Chrome", browser_cookie3.chrome),
        ("Firefox", browser_cookie3.firefox),
    ]

    errors: list[str] = []
    for browser_name, loader in loaders:
        try:
            jar = loader(domain_name=host)
        except Exception as exc:  # pragma: no cover - platform/browser specific
            errors.append(f"{browser_name}: {exc}")
            continue

        pairs: list[str] = []
        for cookie in jar:
            if not cookie.name:
                continue
            pairs.append(f"{cookie.name}={cookie.value}")

        if pairs:
            return "; ".join(pairs), browser_name

    details = "; ".join(errors) if errors else "no browser profile returned cookies"
    if "requires admin" in details.lower():
        raise RuntimeError(
            f"Could not load cookies for {host}. {details}. "
            "On this Windows setup, reading browser cookies is blocked by OS/browser protection. "
            "Use Interactive browser fallback instead, or copy the Cookie header manually from DevTools."
        )
    raise RuntimeError(f"Could not load cookies for {host}. {details}")


def _apply_zhihu_article_reading_mode(soup: BeautifulSoup, source_url: str) -> None:
    if "zhuanlan.zhihu.com" not in source_url:
        return

    for selector in ZHIHU_REMOVE_SELECTORS:
        for node in soup.select(selector):
            node.decompose()

    main_node = soup.find("main")
    if main_node is None:
        return

    wrapper = soup.new_tag("div", attrs={"class": "offline-reading-shell"})
    main_node.wrap(wrapper)

    if soup.head is not None:
        style_soup = BeautifulSoup(OFFLINE_READING_STYLE, "lxml")
        style_tag = style_soup.find("style")
        if style_tag is not None:
            soup.head.append(style_tag)


def sanitize_html_for_offline(html: str, source_url: str = "") -> str:
    soup = BeautifulSoup(html, "lxml")

    for tag in soup.find_all("script"):
        tag.decompose()

    for tag in soup.find_all("iframe"):
        tag.decompose()

    for tag in soup.find_all("link"):
        rel_values = {
            " ".join(str(value).strip().lower().split())
            for value in tag.get("rel", [])
            if str(value).strip()
        }
        if rel_values & PASSIVE_LINK_RELS:
            tag.decompose()

    for tag in soup.find_all("meta"):
        http_equiv = (tag.get("http-equiv") or "").strip().lower()
        if http_equiv == "refresh":
            tag.decompose()

    for tag in soup.find_all(True):
        for attr_name in list(tag.attrs):
            if attr_name.lower().startswith("on"):
                del tag.attrs[attr_name]

    _apply_zhihu_article_reading_mode(soup, source_url)

    return str(soup)


def safe_filename(name: str, max_length: int = 180) -> str:
    value = INVALID_FILENAME_CHARS.sub("_", name).strip(" .")
    if not value:
        value = "unnamed"
    return value[:max_length]


def make_resource_filename(url: str) -> str:
    ext = PurePosixPath(urlparse(url).path).suffix.lower()
    if not ext or len(ext) > 10 or not ext[1:].isalnum():
        ext = ".bin"
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return f"{digest}{ext}"


def guess_resource_type(url: str, content_type: str) -> str:
    ctype = (content_type or "").lower().split(";")[0].strip()
    if ctype == "text/css":
        return "css"
    if ctype in ("application/javascript", "text/javascript"):
        return "js"
    if ctype.startswith("image/"):
        return "images"
    if ctype.startswith("font/") or "font" in ctype:
        return "fonts"
    if ctype.startswith("video/") or ctype.startswith("audio/"):
        return "media"

    ext = PurePosixPath(urlparse(url).path).suffix.lower()
    return EXT_TO_TYPE.get(ext, "other")
