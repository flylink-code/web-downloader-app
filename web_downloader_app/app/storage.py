from pathlib import Path
from urllib.parse import urlparse

from app.utils import safe_filename


def ensure_dir(path: str | Path) -> Path:
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_site_dir(output_dir: str, url: str) -> Path:
    domain = safe_filename(urlparse(url).netloc or "unknown")
    return ensure_dir(Path(output_dir) / domain)


def get_assets_dir(site_dir: Path, resource_type: str) -> Path:
    return ensure_dir(site_dir / "assets" / resource_type)


def unique_html_path(site_dir: Path, filename: str = "index.html") -> Path:
    candidate = site_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    index = 1
    while True:
        next_file = site_dir / f"{stem}_{index}{suffix}"
        if not next_file.exists():
            return next_file
        index += 1


def save_text_file(path: Path, content: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding=encoding)


def save_file(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
