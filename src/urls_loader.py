"""Loader for category URLs defined in urls.txt."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import List
from urllib.parse import unquote, urlparse


@dataclass(frozen=True)
class CategoryTarget:
    category: str
    url: str


def sanitize_slug(raw: str, fallback: str = "uncategorized") -> str:
    """Convert arbitrary category text or URL segment to a safe folder name."""
    text = unicodedata.normalize("NFC", raw or "").strip()
    text = re.sub(r"[\\/:*?\"<>|]+", "_", text)
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"_+", "_", text).strip("._-")
    return text or fallback


def derive_category_from_url(url: str) -> str:
    """Derive a clean category folder name from a gprocurement.go.th URL.

    Strips WebSphere Portal state segments (starting with ``!ut``) so that even
    pasted portal URLs produce a clean category slug.
    """
    parsed = urlparse(url)
    raw_segments = [unquote(seg) for seg in parsed.path.split("/") if seg]

    # Stop before WebSphere Portal state path (!ut/p/...)
    clean_segments: List[str] = []
    for seg in raw_segments:
        if seg.startswith("!ut"):
            break
        clean_segments.append(seg)

    if not clean_segments:
        return "uncategorized"

    # Prefer the last meaningful segment (e.g. ministerial_regulations)
    return sanitize_slug(clean_segments[-1])


def load_urls(urls_file: Path) -> List[CategoryTarget]:
    """Read urls.txt, skipping blank lines and '#' comments.

    Supported formats per line:
      1. ``https://www.gprocurement.go.th/...``
      2. ``custom_category | https://www.gprocurement.go.th/...``
    """
    if not urls_file.exists():
        raise FileNotFoundError(f"URLs file not found: {urls_file}")

    targets: List[CategoryTarget] = []
    seen_urls: set[str] = set()

    for line_no, raw_line in enumerate(urls_file.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if "|" in line and not line.lower().startswith(("http://", "https://")):
            cat_part, url_part = line.split("|", 1)
            url = url_part.strip()
            category = sanitize_slug(cat_part.strip())
        else:
            url = line
            category = derive_category_from_url(url)

        if not url.lower().startswith(("http://", "https://")):
            raise ValueError(f"Invalid URL on line {line_no} of {urls_file}: {raw_line!r}")

        if url in seen_urls:
            continue
        seen_urls.add(url)
        targets.append(CategoryTarget(category=category, url=url))

    return targets
