from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

RESOURCE_SELECTORS = [
    ("link", "href"),
    ("script", "src"),
    ("img", "src"),
    ("source", "src"),
    ("video", "src"),
    ("video", "poster"),
    ("audio", "src"),
]

RESOURCE_LINK_RELS = {
    "apple-touch-icon",
    "icon",
    "manifest",
    "mask-icon",
    "preload",
    "shortcut",
    "shortcut icon",
    "stylesheet",
}


def _resolve_base_url(soup: BeautifulSoup, base_url: str) -> str:
    base_tag = soup.find("base", href=True)
    if base_tag:
        base_url = urljoin(base_url, base_tag["href"])
    return base_url


def _is_resource_tag(tag_name: str, tag) -> bool:
    if tag_name != "link":
        return True

    rel_values = tag.get("rel", [])
    rel_set = {
        " ".join(str(value).strip().lower().split())
        for value in rel_values
        if str(value).strip()
    }
    if rel_set & RESOURCE_LINK_RELS:
        return True

    href = (tag.get("href") or "").lower()
    return href.endswith(".css")


def extract_resources(document: str | BeautifulSoup, base_url: str) -> list[dict]:
    soup = document if isinstance(document, BeautifulSoup) else BeautifulSoup(document, "lxml")
    base_url = _resolve_base_url(soup, base_url)

    resources: list[dict] = []
    for tag_name, attr in RESOURCE_SELECTORS:
        for tag in soup.find_all(tag_name):
            if not _is_resource_tag(tag_name, tag):
                continue
            raw_url = (tag.get(attr) or "").strip()
            if not raw_url or raw_url.startswith(("data:", "javascript:", "#")):
                continue
            absolute_url = urljoin(base_url, raw_url)
            if urlparse(absolute_url).scheme not in ("http", "https"):
                continue
            resources.append({"tag": tag, "attr": attr, "url": absolute_url})
    return resources
