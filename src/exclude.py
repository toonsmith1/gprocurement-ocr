"""Detection logic for non-legal / routine operational notices to exclude from OCR.

Skips routine operational announcements before downloading or calling Typhoon OCR:
  1. Individual debarment / revocation orders (e.g., การเพิกถอนคำสั่งผู้ทิ้งงาน,
     แจ้งเวียนรายชื่อผู้ทิ้งงาน, ยกเลิกการเป็นผู้ทิ้งงาน) — while preserving
     genuine legal rules/guidelines about debarment (แนวทาง/หลักเกณฑ์/กฎกระทรวง/...).
  2. Training, workshop, and seminar invitations (ขอเชิญฝึกอบรม, โครงการฝึกอบรม, สัมมนา).
  3. Focus groups, surveys, draft hearings, and e-catalog product entry invitations.
  4. Optional user-defined keywords / regexes from .env (EXCLUDE_KEYWORDS) or
     exclude_keywords.txt.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

# Guard for debarment rules: if a title looks like a general legal rule, guideline,
# form, or policy about debarment, NEVER exclude it as an individual debarment order.
_DEBARMENT_LEGAL_GUARD_RE = re.compile(
    r"(?:แนวทาง|หลักเกณฑ์|วิธีการ|ซ้อมความเข้าใจ|ซักซ้อม|ระเบียบ|กฎกระทรวง|"
    r"พระราชบัญญัติ|พ\.ร\.บ\.|แบบแจ้ง|คู่มือ|ระบบประเมินผล|คะแนนความเสียหาย|มาตรการ)"
)

# Group 1: Individual debarment / revocation orders (guarded by _DEBARMENT_LEGAL_GUARD_RE)
_DEBARMENT_NOTICE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    (
        "debarment order/revocation",
        re.compile(r"(?:การ)?เพิกถอน(?:คำสั่ง|การเป็น|รายชื่อ)?ผู้ทิ้งงาน"),
    ),
    (
        "debarment order/revocation",
        re.compile(r"(?:การ)?ยกเลิก(?:คำสั่ง|การเป็น|รายชื่อ)?ผู้ทิ้งงาน"),
    ),
    (
        "debarment order/revocation",
        re.compile(r"(?:การ)?แจ้ง(?:เวียน)?(?:การ)?(?:เพิกถอน|ยกเลิก).*ผู้ทิ้งงาน"),
    ),
    (
        "debarment circular",
        re.compile(r"(?:การ)?แจ้ง(?:เวียน)?(?:ราย)?ชื่อผู้ทิ้งงาน"),
    ),
    (
        "debarment circular",
        re.compile(r"(?:การ)?แจ้ง(?:เวียน)?(?:การ)?เป็นผู้ทิ้งงาน"),
    ),
    (
        "debarment circular",
        re.compile(r"(?:การ)?แจ้งเวียนผู้ทิ้งงาน"),
    ),
    (
        "debarment circular",
        re.compile(r"(?:การ)?ประกาศรายชื่อผู้ทิ้งงาน"),
    ),
    (
        "debarment order",
        re.compile(r"(?:การ)?สั่งให้เป็นผู้ทิ้งงาน"),
    ),
)

# Group 2: Training / workshop / seminar invitations
_TRAINING_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    (
        "training/seminar invitation",
        re.compile(r"ขอเชิญ.*(?:ฝึกอบรม|เข้าอบรม|อบรม|สัมมนา)"),
    ),
    (
        "training/seminar announcement",
        re.compile(
            r"(?:^|[\s\"'(])(?:โครงการ(?:ฝึก)?อบรม|โครงการสัมมนา|หลักสูตร(?:ฝึก)?อบรม|"
            r"การฝึกอบรมเชิงปฏิบัติการ|รับสมัคร(?:เข้า)?(?:ฝึก)?อบรม|"
            r"ประชาสัมพันธ์(?:การ)?(?:ฝึก)?อบรม)"
        ),
    ),
    (
        "training survey",
        re.compile(r"สำรวจความต้องการ(?:ฝึก)?อบรม"),
    ),
)

# Group 3: Routine invitations (Focus Group, e-Catalog data entry, surveys, draft hearings)
_ROUTINE_INVITATION_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    (
        "meeting/focus-group invitation",
        re.compile(
            r"ขอเชิญ.*(?:ประชุมกลุ่มย่อย|focus\s*group|ประชุมชี้แจง|ร่วมรับฟัง|รับฟังความคิดเห็น)",
            re.IGNORECASE,
        ),
    ),
    (
        "e-catalog data-entry notice",
        re.compile(
            r"(?:ขอเชิญ|ขยายระยะเวลา)บันทึก(?:ข้อมูล)?สินค้า.*e\s*[-–]\s*catalog",
            re.IGNORECASE,
        ),
    ),
    (
        "survey/questionnaire",
        re.compile(r"(?:ขอความร่วมมือ|การ)?(?:ตอบ)?แบบสอบถาม"),
    ),
    (
        "opinion survey",
        re.compile(r"(?:^|[\s\"'(])(?:การ)?สำรวจความ(?:คิด)?เห็น"),
    ),
    (
        "draft public hearing",
        re.compile(r"(?:^|[\s\"'(])(?:โครงการ|การ)รับฟังความคิดเห็น"),
    ),
    (
        "draft spec review request",
        re.compile(r"ขอความอนุเคราะห์พิจารณาร่าง"),
    ),
)


# Group 5: Legacy repealed-2535 or expired COVID-19 temporary relief consultation rulings
# (ONLY applied when _is_consultation_doc(...) is True, so active circulars are never touched.)
_LEGACY_CONSULTATION_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    (
        "repealed 2535 regulation consultation",
        re.compile(r"ระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ.*(?:2535|๒๕๓๕)"),
    ),
    (
        "expired COVID-19 temporary relief consultation",
        re.compile(
            r"(?:โควิด|covid|โรคติดเชื้อไวรัสโคโรนา|ค่าปรับเป็นอัตราร้อยละ\s*0|"
            r"มาตรการให้ความช่วยเหลือผู้ประกอบการ.*(?:แพร่ระบาด|โควิด))",
            re.IGNORECASE,
        ),
    ),
)


def _normalize_text(text: str) -> str:
    norm = unicodedata.normalize("NFC", text or "")
    return re.sub(r"\s+", " ", norm).strip()


def _is_consultation_doc(title: str, category: str = "", topic: str = "") -> bool:
    t = _normalize_text(title).lower()
    c = _normalize_text(category).lower()
    topic_norm = _normalize_text(topic).lower()
    # Never classify circular letters (/ว XXX) as individual consultation rulings
    if re.search(r"/\s*ว\s*\d+", t):
        return False
    return (
        "หารือ" in c
        or "diagnosis_diag" in c
        or "ข้อวินิจฉัย ข้อหารือ" in topic_norm
        or t.startswith("ข้อหารือ")
        or "ข้อวินิจฉัย ข้อหารือ" in t
    )


def load_custom_exclude_keywords(
    *,
    env_keywords: str = "",
    keywords_file: Optional[Path] = None,
) -> List[str]:
    """Load custom exclusion keywords/regexes from env (comma-separated) and optional file.

    Entries starting with ``re:`` are treated as regular expressions; all other entries
    are matched as case-insensitive substrings against the document title.
    """
    result: List[str] = []
    seen = set()

    def _add(raw: str) -> None:
        item = _normalize_text(raw)
        if not item or item in seen:
            return
        seen.add(item)
        result.append(item)

    if env_keywords:
        for part in env_keywords.split(","):
            _add(part)

    if keywords_file is not None and keywords_file.exists():
        for raw_line in keywords_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            _add(line)

    return result


def detect_excluded(
    title: str,
    *,
    enable_builtin: bool = True,
    custom_keywords: Sequence[str] = (),
    category: str = "",
    topic: str = "",
) -> Optional[str]:
    """Return a non-empty reason string if the document should be excluded from OCR, else None."""
    norm = _normalize_text(title)
    if not norm:
        return None

    # 1. User-defined custom keywords / regexes (always honored when provided)
    for kw in custom_keywords:
        entry = _normalize_text(kw)
        if not entry:
            continue
        if entry.lower().startswith("re:"):
            pattern_str = entry[3:].strip()
            if not pattern_str:
                continue
            try:
                m = re.search(pattern_str, norm, re.IGNORECASE)
            except re.error:
                continue
            if m:
                return f"Excluded by custom regex ({pattern_str}): {m.group(0)}"
        else:
            if entry.lower() in norm.lower():
                return f"Excluded by custom keyword: {entry}"

    if not enable_builtin:
        return None

    # 2. Training / seminar / workshop invitations
    for label, pattern in _TRAINING_PATTERNS:
        m = pattern.search(norm)
        if m:
            snippet = m.group(0).strip()
            return f"Excluded routine notice ({label}): {snippet[:60]}"

    # 3. Routine invitations (Focus Group, e-catalog entry, surveys, draft hearings)
    for label, pattern in _ROUTINE_INVITATION_PATTERNS:
        m = pattern.search(norm)
        if m:
            snippet = m.group(0).strip()
            return f"Excluded routine notice ({label}): {snippet[:60]}"

    # 4. Individual debarment / revocation orders (skip if it's a general legal guideline)
    if not _DEBARMENT_LEGAL_GUARD_RE.search(norm):
        for label, pattern in _DEBARMENT_NOTICE_PATTERNS:
            m = pattern.search(norm)
            if m:
                snippet = m.group(0).strip()
                return f"Excluded routine notice ({label}): {snippet[:60]}"

    # 5. Legacy consultation rulings (repealed 2535 regulation / expired COVID-19 temporary relief)
    if _is_consultation_doc(norm, category, topic):
        for label, pattern in _LEGACY_CONSULTATION_PATTERNS:
            m = pattern.search(norm)
            if m:
                snippet = m.group(0).strip()
                return f"Excluded consultation ({label}): {snippet[:60]}"

    return None


def describe_filter_status(
    *,
    enable_builtin: bool,
    custom_keywords: Iterable[str],
) -> str:
    custom_count = len(list(custom_keywords))
    if not enable_builtin and custom_count == 0:
        return "off"
    parts = []
    if enable_builtin:
        parts.append("builtin")
    if custom_count:
        parts.append(f"+{custom_count} custom")
    return " ".join(parts)
