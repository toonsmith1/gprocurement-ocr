"""Detection logic for cancelled / revoked documents on gprocurement.go.th."""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

from bs4 import Tag

# Match explicit cancellation tags inside parentheses or brackets, e.g.:
#   (ยกเลิก), [ยกเลิก], (ยกเลิกแล้ว), (ถูกยกเลิก), (ยกเลิกโดย...), (ยกเลิกตาม...)
_THAI_BRACKETED_CANCEL_RE = re.compile(
    r"[(（\[]\s*(?:ถูก)?ยกเลิก"
    r"(?:แล้ว|ทั้งฉบับ|การใช้งาน|ประกาศ|ระเบียบ|โดย[^)）\]]*|ตาม[^)）\]]*)?"
    r"\s*[)）\]]"
)

# Match explicit passive / completed Thai cancellation phrases without false-positiving
# on new active documents like "ยกเลิกประกาศ..." or "การยกเลิกสัญญา..."
_THAI_STATUS_PHRASE_RE = re.compile(
    r"(?<!การ)(?:ยกเลิกแล้ว|ถูกยกเลิก|ยกเลิกการใช้งาน|ยกเลิกทั้งฉบับ|สิ้นผลบังคับใช้)"
)

# Match explicit English cancellation tags in parentheses or brackets
_EN_BRACKETED_CANCEL_RE = re.compile(
    r"[(（\[]\s*cancell?ed\s*[)）\]]",
    re.IGNORECASE,
)

# Match trailing separator + "ยกเลิก" at end of title (e.g., "... พ.ศ. 2560 - ยกเลิก")
_TRAILING_CANCEL_RE = re.compile(r"[\-–—:/|]\s*ยกเลิก\s*$")

_LINE_THROUGH_STYLE_RE = re.compile(
    r"text-decoration(?:-line)?\s*:[^;]*\bline-through\b",
    re.IGNORECASE,
)

_STRIKE_TAGS = {"s", "del", "strike"}
_STRIKE_CLASSES = {"line-through", "strikethrough", "strike", "text-decoration-line-through"}


def _normalize_text(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def _has_meaningful_text(tag: Tag) -> bool:
    return bool(tag.get_text(" ", strip=True))


def _check_html_strikethrough(element: Optional[Tag]) -> Optional[str]:
    """Check whether the title/row HTML carries strikethrough tags or CSS line-through."""
    if element is None:
        return None

    # Inspect the element itself plus all its descendants
    candidates = [element, *element.find_all(True)]
    for node in candidates:
        if not isinstance(node, Tag):
            continue
        if not _has_meaningful_text(node):
            continue

        tag_name = (node.name or "").lower()
        if tag_name in _STRIKE_TAGS:
            return f"HTML strikethrough (<{tag_name}>)"

        style = node.get("style") or ""
        if isinstance(style, str) and _LINE_THROUGH_STYLE_RE.search(style):
            return "HTML CSS line-through"

        classes = node.get("class") or []
        if isinstance(classes, str):
            classes = classes.split()
        lowered_classes = {c.lower() for c in classes if isinstance(c, str)}
        matched_cls = lowered_classes.intersection(_STRIKE_CLASSES)
        if matched_cls:
            return f"HTML class strikethrough ({sorted(matched_cls)[0]})"

    return None


def _check_text_patterns(text: str, source_label: str = "title") -> Optional[str]:
    norm = _normalize_text(text)
    if not norm:
        return None

    m = _THAI_BRACKETED_CANCEL_RE.search(norm)
    if m:
        return f"Matched cancelled tag in {source_label}: {m.group(0)}"

    m = _EN_BRACKETED_CANCEL_RE.search(norm)
    if m:
        return f"Matched cancelled tag in {source_label}: {m.group(0)}"

    m = _THAI_STATUS_PHRASE_RE.search(norm)
    if m:
        return f"Matched cancelled phrase in {source_label}: {m.group(0)}"

    if source_label == "title":
        m = _TRAILING_CANCEL_RE.search(norm)
        if m:
            return f"Matched trailing cancelled marker in {source_label}: {m.group(0).strip()}"

    return None


# Match explicit cancellation status placed in the first column (เลขที่หนังสือ / สถานะ),
# e.g., "ยกเลิก", "ยกเลิกแล้ว", "ถูกยกเลิก", "ยกเลิกโดย ว 481", "Cancelled"
_COLUMN_CANCEL_STATUS_RE = re.compile(
    r"^(?:[(（\[]\s*)?(?:(?:ถูก)?ยกเลิก(?:\s*(?:แล้ว|ทั้งฉบับ|การใช้งาน|ประกาศ|ระเบียบ|โดย.*|ตาม.*|[(（\[].*))?|cancell?ed(?:\b.*)?)(?:\s*[)）\]])?$",
    re.IGNORECASE,
)


def _check_column_status(text: str, source_label: str) -> Optional[str]:
    norm = _normalize_text(text)
    if not norm:
        return None

    m = _COLUMN_CANCEL_STATUS_RE.match(norm)
    if m:
        return f"Matched cancelled status in {source_label} column: {norm}"

    return _check_text_patterns(norm, source_label=source_label)


def detect_cancelled(
    title: str,
    html_element: Optional[Tag] = None,
    filename: str = "",
    doc_no: str = "",
    topic: str = "",
) -> Optional[str]:
    """Return a non-empty reason string if the document is marked cancelled, else None.

    Checks:
      1. HTML strikethrough (<s>, <del>, CSS line-through) on the title/row element
      2. Explicit cancellation status in the first column (doc_no) or topic column
      3. Bracketed tags / status phrases / trailing markers in title
      4. Explicit tags / status phrases in filename

    Carefully avoids false positives on new active regulations whose title begins
    with or discusses cancellation (e.g., "ยกเลิกประกาศ..." or "การยกเลิกสัญญา...").
    """
    html_reason = _check_html_strikethrough(html_element)
    if html_reason:
        return html_reason

    if doc_no:
        doc_no_reason = _check_column_status(doc_no, source_label="doc_no")
        if doc_no_reason:
            return doc_no_reason

    if topic:
        topic_reason = _check_column_status(topic, source_label="topic")
        if topic_reason:
            return topic_reason

    title_reason = _check_text_patterns(title, source_label="title")
    if title_reason:
        return title_reason

    if filename:
        # Check filename only for bracketed tags / explicit status phrases
        fn_reason = _check_text_patterns(filename, source_label="filename")
        if fn_reason:
            return fn_reason

    return None
