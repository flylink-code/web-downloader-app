import hashlib
import re
from pathlib import PurePosixPath
from urllib.parse import urlparse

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
