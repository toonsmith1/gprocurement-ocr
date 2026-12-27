"""Loader for category URLs defined in urls.txt."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional
from urllib.parse import unquote, urlparse


def normalize_year_to_ce(raw: Any) -> Optional[int]:
    """Normalize a Buddhist Era (>= 2400) or Common Era (1900..2399) year to CE."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError(f"Invalid year value: {raw!r}")
    s = str(raw).strip()
    if not s:
        return None
    val = int(s)
    if val >= 2400:
        return val - 543
    if 1900 <= val < 2400:
        return val
    raise ValueError(f"Year out of supported range (1900..2399 CE or >=2400 BE): {raw!r}")


@dataclass(frozen=True)
class CategoryTarget:
    category: str
    url: str
    min_year_ce: Optional[int] = None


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
      3. ``custom_category | https://www.gprocurement.go.th/... | min_year=2567``
      4. ``https://www.gprocurement.go.th/... | min_year=2567``
    """
    if not urls_file.exists():
        raise FileNotFoundError(f"URLs file not found: {urls_file}")

    targets: List[CategoryTarget] = []
    seen_urls: set[str] = set()

    for line_no, raw_line in enumerate(urls_file.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        parts = [p.strip() for p in line.split("|") if p.strip()]
        url_idx = next(
            (i for i, p in enumerate(parts) if p.lower().startswith(("http://", "https://"))),
            None,
        )
        if url_idx is None:
            raise ValueError(f"Invalid URL on line {line_no} of {urls_file}: {raw_line!r}")

        url = parts[url_idx]
        cat_parts = parts[:url_idx]
        opt_parts = parts[url_idx + 1 :]

        category = sanitize_slug(cat_parts[0]) if cat_parts else derive_category_from_url(url)
        min_year_ce: Optional[int] = None
        for opt in opt_parts:
            if "=" in opt:
                key, val = opt.split("=", 1)
                key_low = key.strip().lower()
                if key_low in {"min_year", "min-year"}:
                    try:
                        min_year_ce = normalize_year_to_ce(val)
                    except ValueError as exc:
                        raise ValueError(
                            f"Invalid min_year on line {line_no} of {urls_file}: {opt!r} ({exc})"
                        ) from exc
                else:
                    raise ValueError(
                        f"Unknown option on line {line_no} of {urls_file}: {opt!r}"
                    )
            else:
                raise ValueError(
                    f"Invalid option syntax on line {line_no} of {urls_file}: {opt!r}"
                )

        if url in seen_urls:
            continue
        seen_urls.add(url)
        targets.append(CategoryTarget(category=category, url=url, min_year_ce=min_year_ce))

    return targets
