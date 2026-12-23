"""Layer 1 deterministic legal entity & reference extractor (100% free, zero API calls).

Handles Thai and Arabic numerals (มาตรา ๕๖ -> มาตรา 56), English translations
(Section 56 -> มาตรา 56), Ministry Regulation clauses (ข้อ XX), circular letter
numbers (ว XXX), B.E. years, edition numbers, and rule-based topic tagging.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from .models import CONTROLLED_TOPICS, thai_to_arabic_digits

# Regexes run on Arabic-digit-normalized text
_THAI_SECTION_RE = re.compile(r"มาตรา\s*(\d{1,3})\b")
_EN_SECTION_RE = re.compile(r"\bSection\s*(\d{1,3})\b", re.IGNORECASE)
_CLAUSE_RE = re.compile(r"(?:ระเบียบ[^。\n]{0,60}?)?ข้อ\s*(\d{1,3})\b")
_CIRCULAR_RE = re.compile(
    r"(?:กค\s*[\d./]+\s*/\s*)?ว\s*(\d{1,4})\b"
)
_YEAR_BE_RE = re.compile(r"(?:พ\.ศ\.|B\.E\.)\s*(25\d{2}|26\d{2})", re.IGNORECASE)
_EDITION_TH_RE = re.compile(r"ฉบับที่\s*(\d{1,2})")
_EDITION_EN_RE = re.compile(r"\(No\.\s*(\d{1,2})\)", re.IGNORECASE)

# Rule-based keyword cues mapped to CONTROLLED_TOPICS
TOPIC_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "วิธีเฉพาะเจาะจง": ("เฉพาะเจาะจง", "specific method", "specific methods"),
    "วิธีคัดเลือกและเชิญชวนทั่วไป": ("วิธีคัดเลือก", "เชิญชวนทั่วไป", "e-bidding", "e-market", "selection method"),
    "วงเงินจัดซื้อจัดจ้าง": ("วงเงิน", "ไม่ทำข้อตกลงเป็นหนังสือ", "budget for procurement", "written agreement"),
    "พัสดุที่รัฐต้องการส่งเสริมหรือสนับสนุน": (
        "ส่งเสริมหรือสนับสนุน",
        "ส่งเสริมสนับสนุน",
        "promote or support",
        "made in thailand",
        "mit",
    ),
    "การขึ้นทะเบียนผู้ประกอบการ": ("ขึ้นทะเบียนผู้ประกอบการ", "registration of business operators", "ผู้ประกอบการงานก่อสร้าง"),
    "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา": ("ที่ปรึกษา", "consultant", "consultants"),
    "งานจ้างออกแบบและควบคุมงานก่อสร้าง": ("ออกแบบหรือควบคุมงาน", "ควบคุมงานก่อสร้าง", "design or construction work supervision", "อัตราค่าจ้างผู้ให้บริการ"),
    "ราคากลางและงานก่อสร้าง": ("ราคากลาง", "ค่า K", "factor f", "สูตรปรับราคา", "งานก่อสร้าง"),
    "การตรวจรับพัสดุและผู้ตรวจรับ": ("ตรวจรับพัสดุ", "ผู้ตรวจรับ", "supply assessment officer", "acceptance"),
    "สัญญาและการบริหารสัญญา": ("สัญญา", "ค่าปรับ", "หลักประกันสัญญา", "บอกเลิกสัญญา", "งดหรือลดค่าปรับ"),
    "การทิ้งงาน": ("ทิ้งงาน", "ผู้ทิ้งงาน", "เพิกถอนการเป็นผู้ทิ้งงาน"),
    "การอุทธรณ์และร้องเรียน": ("อุทธรณ์", "สิทธิอุทธรณ์", "ร้องเรียน", "appeal"),
    "หน่วยงานของรัฐและขอบเขตบังคับใช้": ("หน่วยงานอื่นเป็นหน่วยงานของรัฐ", "หน่วยงานอื่นที่เป็นหน่วยงานของรัฐ", "other agencies shall be state agencies"),
    "ข้อตกลงคุณธรรมและความโปร่งใส": ("ข้อตกลงคุณธรรม", "ผู้สังเกตการณ์", "ความโปร่งใส", "integrity pact"),
    "การจำหน่ายพัสดุและควบคุมพัสดุ": ("จำหน่ายพัสดุ", "ควบคุมพัสดุ", "ครุภัณฑ์ชำรุด", "ตรวจสอบพัสดุประจำปี"),
    "การเช่าและการแลกเปลี่ยนพัสดุ": ("การเช่า", "แลกเปลี่ยนพัสดุ"),
    "ระบบ_e-GP_และวิธีการทางอิเล็กทรอนิกส์": ("e-gp", "ระบบเครือข่ายสารสนเทศ", "อิเล็กทรอนิกส์"),
}

DOC_TYPE_PREFIX: Dict[str, str] = {
    "พ.ร.บ.": "ACT",
    "กฎกระทรวง": "MR",
    "ระเบียบ": "REG",
    "ประกาศ": "ANN",
    "หนังสือเวียน": "CIR",
    "คู่มือ": "MAN",
    "เอกสารอื่น": "DOC",
}


def detect_language(title: str, body: str) -> str:
    sample = f"{title}\n{body[:1500]}"
    thai_chars = sum(1 for ch in sample if "\u0e00" <= ch <= "\u0e7f")
    latin_chars = sum(1 for ch in sample if ("a" <= ch.lower() <= "z"))
    if latin_chars >= 40 and latin_chars > thai_chars * 2:
        return "en"
    return "th"


def detect_doc_type(title: str, category: str) -> str:
    t = unicodedata.normalize("NFC", title or "").strip().lower()
    c = unicodedata.normalize("NFC", category or "").strip().lower()
    if "เวียน" in c or "circular" in c or re.search(r"กค\s*04\d+", t) or re.search(r"/\s*ว\s*\d+", t):
        return "หนังสือเวียน"
    if "กฎกระทรวง" in t or "ministerial regulation" in t or "ministerial" in c:
        return "กฎกระทรวง"
    if t.startswith("ระเบียบ") or "ระเบียบ" in c or "regulation_of_the_ministry" in c or "regulation of the ministry" in t:
        return "ระเบียบ"
    if "คู่มือ" in t or "ราคากลาง" in c or "manual" in c:
        return "คู่มือ"
    if t.startswith("ประกาศ") or "announce" in c:
        return "ประกาศ"
    if t.startswith("พระราชบัญญัติ") or t.startswith("พ.ร.บ.") or "พระราชบัญญัติ" in c or (
        "act on public procurement" in t and "ministerial regulation" not in t
    ):
        return "พ.ร.บ."
    return "เอกสารอื่น"


def extract_year_be(title: str, doc_date: str, body: str) -> Optional[int]:
    for source in (title, body[:1200]):
        norm = thai_to_arabic_digits(source or "")
        m = _YEAR_BE_RE.search(norm)
        if m:
            return int(m.group(1))
    if doc_date and len(doc_date) >= 4 and doc_date[:4].isdigit():
        y = int(doc_date[:4])
        return y if y >= 2400 else (y + 543)
    return None


def extract_edition(title: str, body: str) -> Optional[int]:
    for source in (title, body[:800]):
        norm = thai_to_arabic_digits(source or "")
        m = _EDITION_TH_RE.search(norm) or _EDITION_EN_RE.search(norm)
        if m:
            return int(m.group(1))
    return None


def make_neuron_id(doc_type: str, year_be: Optional[int], uuid: str) -> str:
    prefix = DOC_TYPE_PREFIX.get(doc_type, "DOC")
    yr = str(year_be) if year_be else "0000"
    short_id = uuid.replace("-", "")[:8]
    return f"{prefix}-{yr}-{short_id}"


def compute_content_hash(title: str, body: str) -> str:
    h = hashlib.sha256(f"{title}\n{body}".encode("utf-8")).hexdigest()
    return h[:16]


def extract_sections(text: str) -> List[str]:
    """Extract cited Act sections (พ.ร.บ. 2560 has Sections 1-132)."""
    norm = thai_to_arabic_digits(text or "")
    nums: set[int] = set()
    for m in _THAI_SECTION_RE.finditer(norm):
        n = int(m.group(1))
        if 1 <= n <= 132:
            nums.add(n)
    for m in _EN_SECTION_RE.finditer(norm):
        n = int(m.group(1))
        if 1 <= n <= 132:
            nums.add(n)
    return [f"มาตรา {n}" for n in sorted(nums)]


def extract_clauses(text: str, doc_type: str) -> List[str]:
    """Extract cited Ministry Regulation clauses (relevant mostly for circulars/announcements)."""
    if doc_type not in {"หนังสือเวียน", "ประกาศ", "คู่มือ"}:
        return []
    norm = thai_to_arabic_digits(text or "")
    nums: set[int] = set()
    for m in _CLAUSE_RE.finditer(norm):
        n = int(m.group(1))
        if 1 <= n <= 225:
            nums.add(n)
    return [f"ข้อ {n}" for n in sorted(nums)]


def extract_circular_refs(text: str, own_doc_no: str = "") -> List[str]:
    norm = thai_to_arabic_digits(text or "")
    own_norm = thai_to_arabic_digits(own_doc_no or "")
    own_nums = {int(m.group(1)) for m in _CIRCULAR_RE.finditer(own_norm)}
    nums: set[int] = set()
    for m in _CIRCULAR_RE.finditer(norm):
        n = int(m.group(1))
        if 1 <= n <= 9999 and n not in own_nums:
            nums.add(n)
    return [f"ว {n}" for n in sorted(nums)]


def extract_rule_topics(title: str, body: str) -> List[str]:
    """Deterministic topic tagging against CONTROLLED_TOPICS."""
    haystack = unicodedata.normalize("NFC", f"{title}\n{body[:3000]}").lower()
    matched: List[str] = []
    for topic in CONTROLLED_TOPICS:
        kws = TOPIC_KEYWORDS.get(topic, ())
        if any(kw.lower() in haystack for kw in kws):
            matched.append(topic)
    if not matched:
        matched.append("แนวทางปฏิบัติและข้อหารือทั่วไป")
    return matched[:4]
