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
_THAI_SECTION_RE = re.compile(r"มาตรา\s*(\d{1,3})\b(?!/\d)")
_EN_SECTION_RE = re.compile(r"\bSection\s*(\d{1,3})\b", re.IGNORECASE)
_RELATED_SECTION_NUM_RE = re.compile(r"มาตรา\s*(\d{1,4}(?:/\d{1,2})?)")
_CLAUSE_RE = re.compile(r"(?:ระเบียบ[^。\n]{0,60}?)?ข้อ\s*(\d{1,3})\b")
_CIRCULAR_RE = re.compile(
    r"(?:กค\s*[\d./]+\s*/\s*)?ว\s*(\d{1,4})\b"
)
_YEAR_BE_RE = re.compile(r"(?:พ\.ศ\.|B\.E\.)\s*(25\d{2}|26\d{2}|24\d{2})", re.IGNORECASE)
_EDITION_TH_RE = re.compile(r"ฉบับที่\s*(\d{1,2})")
_EDITION_EN_RE = re.compile(r"\(No\.\s*(\d{1,2})\)", re.IGNORECASE)

# Known external related laws & their isolated section namespaces so sections never
# collide with พ.ร.บ. จัดซื้อจัดจ้างฯ พ.ศ. 2560 (Sections 1-132).
# Tuple: (namespace_prefix, max_section_num, title_or_citation_regex)
RELATED_LAW_SPECS: Tuple[Tuple[str, int, re.Pattern[str]], ...] = (
    (
        "ป.พ.พ.",
        1755,
        re.compile(r"(?:ประมวลกฎหมายแพ่งและพาณิชย์|ป\.พ\.พ\.|civil and commercial code)", re.IGNORECASE),
    ),
    (
        "พ.ร.บ.วิ.ปกครอง",
        150,
        re.compile(r"(?:วิธีปฏิบัติราชการทางปกครอง|วิ\.ปกครอง)"),
    ),
    (
        "พ.ร.บ.ละเมิด",
        50,
        re.compile(r"ความรับผิดทางละเมิดของเจ้าหน้าที่"),
    ),
    (
        "พ.ร.บ.ข้อมูลข่าวสาร",
        80,
        re.compile(r"ข้อมูลข่าวสารของราชการ"),
    ),
    (
        "พ.ร.บ.ศาลปกครอง",
        200,
        re.compile(r"(?:จัดตั้งศาลปกครองและวิธีพิจารณาคดีปกครอง|ศาลปกครองและวิธีพิจารณาคดีปกครอง)"),
    ),
    (
        "พ.ร.บ.ระเบียบบริหารฯ",
        150,
        re.compile(r"ระเบียบบริหารราชการแผ่นดิน"),
    ),
    (
        "พ.ร.บ.วินัยการเงินฯ",
        120,
        re.compile(r"วินัยการเงินการคลังของรัฐ"),
    ),
    (
        "พ.ร.บ.วิธีการงบประมาณ",
        100,
        re.compile(r"วิธีการงบประมาณ"),
    ),
    (
        "พ.ร.ป.ป.ป.ช.",
        220,
        re.compile(r"(?:การป้องกันและปราบปรามการทุจริต|พ\.ร\.ป\.\s*ป\.ป\.ช\.|กฎหมาย\s*ป\.ป\.ช\.)"),
    ),
    (
        "พ.ร.ป.สตง.",
        130,
        re.compile(r"(?:ว่าด้วยการตรวจเงินแผ่นดิน|พ\.ร\.ป\.\s*สตง\.|กฎหมาย\s*สตง\.)"),
    ),
    (
        "ป.อาญา",
        400,
        re.compile(r"(?:ประมวลกฎหมายอาญา|ป\.อาญา)"),
    ),
    (
        "พ.ร.บ.ธุรกรรมฯ",
        70,
        re.compile(r"ธุรกรรมทางอิเล็กทรอนิกส์"),
    ),
    (
        "พ.ร.ก.ประชุมฯ",
        30,
        re.compile(r"การประชุมผ่านสื่ออิเล็กทรอนิกส์"),
    ),
    (
        "พ.ร.บ.PDPA",
        110,
        re.compile(r"(?:คุ้มครองข้อมูลส่วนบุคคล|\bpdpa\b)", re.IGNORECASE),
    ),
    (
        "พ.ร.บ.ฮั้วประมูล",
        25,
        re.compile(r"(?:ความผิดเกี่ยวกับการเสนอราคาต่อหน่วยงานของรัฐ|พ\.ร\.บ\.\s*ฮั้ว)"),
    ),
    (
        "พ.ร.บ.ปฏิบัติราชการฯ",
        40,
        re.compile(r"การปฏิบัติราชการทางอิเล็กทรอนิกส์"),
    ),
    (
        "ประมวลรัษฎากร",
        150,
        re.compile(r"ประมวลรัษฎากร"),
    ),
)

_RELATED_CATEGORY_CUES = (
    "กฎหมายที่เกี่ยวข้อง",
    "กฎหมายข้างเคียง",
    "related_law",
    "related-law",
    "civil_code",
    "ป.พ.พ",
)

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
    "สัญญาและการบริหารสัญญา": (
        "สัญญา",
        "ค่าปรับ",
        "เบี้ยปรับ",
        "หลักประกันสัญญา",
        "บอกเลิกสัญญา",
        "เลิกสัญญา",
        "งดหรือลดค่าปรับ",
        "เหตุสุดวิสัย",
        "จ้างทำของ",
        "ชำรุดบกพร่อง",
        "โอนสิทธิเรียกร้อง",
        "ค้ำประกัน",
        "ผิดนัด",
        "อายุความ",
    ),
    "การทิ้งงาน": ("ทิ้งงาน", "ผู้ทิ้งงาน", "เพิกถอนการเป็นผู้ทิ้งงาน"),
    "การอุทธรณ์และร้องเรียน": ("อุทธรณ์", "สิทธิอุทธรณ์", "ร้องเรียน", "appeal"),
    "หน่วยงานของรัฐและขอบเขตบังคับใช้": ("หน่วยงานอื่นเป็นหน่วยงานของรัฐ", "หน่วยงานอื่นที่เป็นหน่วยงานของรัฐ", "other agencies shall be state agencies"),
    "ข้อตกลงคุณธรรมและความโปร่งใส": ("ข้อตกลงคุณธรรม", "ผู้สังเกตการณ์", "ความโปร่งใส", "integrity pact"),
    "การจำหน่ายพัสดุและควบคุมพัสดุ": ("จำหน่ายพัสดุ", "ควบคุมพัสดุ", "ครุภัณฑ์ชำรุด", "ตรวจสอบพัสดุประจำปี"),
    "การเช่าและการแลกเปลี่ยนพัสดุ": ("การเช่า", "เช่าทรัพย์", "แลกเปลี่ยนพัสดุ", "ซื้อขาย"),
    "ระบบ_e-GP_และวิธีการทางอิเล็กทรอนิกส์": ("e-gp", "ระบบเครือข่ายสารสนเทศ", "อิเล็กทรอนิกส์"),
}

DOC_TYPE_PREFIX: Dict[str, str] = {
    "พ.ร.บ.": "ACT",
    "กฎกระทรวง": "MR",
    "ระเบียบ": "REG",
    "ประกาศ": "ANN",
    "หนังสือเวียน": "CIR",
    "คู่มือ": "MAN",
    "กฎหมายที่เกี่ยวข้อง": "LAW",
    "คำวินิจฉัยอุทธรณ์": "APL",
    "ข้อหารือ กวจ.": "CON",
    "เอกสารอื่น": "DOC",
}


def detect_language(title: str, body: str) -> str:
    sample = f"{title}\n{body[:1500]}"
    thai_chars = sum(1 for ch in sample if "\u0e00" <= ch <= "\u0e7f")
    latin_chars = sum(1 for ch in sample if ("a" <= ch.lower() <= "z"))
    if latin_chars >= 40 and latin_chars > thai_chars * 2:
        return "en"
    return "th"


def detect_related_law_namespace(title: str, category: str = "") -> Optional[str]:
    """Return the isolated section namespace prefix (e.g. 'ป.พ.พ.') for a related external law."""
    combined = unicodedata.normalize("NFC", f"{title or ''} {category or ''}")
    for prefix, _, pattern in RELATED_LAW_SPECS:
        if pattern.search(combined):
            return prefix
    return None


def detect_doc_type(title: str, category: str) -> str:
    t = unicodedata.normalize("NFC", title or "").strip().lower()
    c = unicodedata.normalize("NFC", category or "").strip().lower()
    if any(cue in c for cue in _RELATED_CATEGORY_CUES):
        return "กฎหมายที่เกี่ยวข้อง"
    if (
        "อุทธรณ์" in c
        or "appeal" in c
        or t.startswith("แจ้งผลการพิจารณาอุทธรณ์")
        or t.startswith("จ้งผลการพิจารณาอุทธรณ์")
        or t.startswith("คำวินิจฉัยอุทธรณ์")
    ):
        return "คำวินิจฉัยอุทธรณ์"
    if (
        "หารือ" in c
        or "diagnosis_diag" in c
        or t.startswith("ข้อหารือ")
        or "ข้อวินิจฉัย ข้อหารือ" in t
    ) and not re.search(r"/\s*ว\s*\d+", t):
        return "ข้อหารือ กวจ."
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
    # External related laws placed outside the related folder (e.g. ป.พ.พ., พ.ร.บ.วิ.ปกครอง)
    if detect_related_law_namespace(title) is not None and "จัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ" not in t:
        return "กฎหมายที่เกี่ยวข้อง"
    if t.startswith("พระราชบัญญัติ") or t.startswith("พ.ร.บ.") or "พระราชบัญญัติ" in c or (
        "act on public procurement" in t and "ministerial regulation" not in t
    ):
        return "พ.ร.บ."
    return "เอกสารอื่น"


def extract_year_be(title: str, doc_date: str, body: str, *, prefer_doc_date: bool = False) -> Optional[int]:
    if prefer_doc_date and doc_date and len(doc_date) >= 4 and doc_date[:4].isdigit():
        y = int(doc_date[:4])
        return y if y >= 2400 else (y + 543)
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


def _section_sort_key(sec_num: str) -> Tuple[int, int]:
    if "/" in sec_num:
        a, b = sec_num.split("/", 1)
        return (int(a), int(b))
    return (int(sec_num), 0)


def _extract_related_law_citations(norm_text: str) -> Tuple[List[str], List[Tuple[int, int]]]:
    """Find explicit citations to external related laws (e.g. 'ป.พ.พ. มาตรา 383 และมาตรา 384').

    Returns (namespaced_section_labels, matched_spans) so matched spans can be masked
    before extracting พ.ร.บ. 2560 sections, preventing section-number collisions.
    """
    found: Dict[str, set[str]] = {}
    masked_spans: List[Tuple[int, int]] = []

    for prefix, max_num, law_re in RELATED_LAW_SPECS:
        for m_law in law_re.finditer(norm_text):
            # Look ahead up to 120 chars (stopping at newline or mention of พ.ร.บ. จัดซื้อจัดจ้าง)
            tail_start = m_law.end()
            tail = norm_text[tail_start : tail_start + 120]
            stop_m = re.search(r"[\n;]|จัดซื้อจัดจ้าง|ระเบียบกระทรวงการคลัง", tail)
            if stop_m:
                tail = tail[: stop_m.start()]
            # Match consecutive "มาตรา X" references tied to this external law
            sec_matches = list(_RELATED_SECTION_NUM_RE.finditer(tail))
            if not sec_matches:
                continue
            # First section must appear soon after the law name (within 35 chars)
            if sec_matches[0].start() > 35:
                continue
            prev_end = sec_matches[0].start()
            for sm in sec_matches:
                # Subsequent chained sections must follow closely (e.g. "และมาตรา 384", "วรรคสอง มาตรา 385")
                if sm.start() - prev_end > 45:
                    break
                sec_str = sm.group(1)
                base_num = int(sec_str.split("/", 1)[0])
                if 1 <= base_num <= max_num:
                    found.setdefault(prefix, set()).add(sec_str)
                    masked_spans.append((tail_start + sm.start(), tail_start + sm.end()))
                prev_end = sm.end()

        # Also catch reverse Thai phrasing: "มาตรา 383 แห่งประมวลกฎหมายแพ่งและพาณิชย์" / "มาตรา 8 ของ ป.พ.พ."
        rev_re = re.compile(
            r"มาตรา\s*(\d{1,4}(?:/\d{1,2})?)(?:\s*วรรค\S+)?\s*(?:แห่ง|ของ|ตาม)\s*" + law_re.pattern,
            re.IGNORECASE,
        )
        for rm in rev_re.finditer(norm_text):
            sec_str = rm.group(1)
            base_num = int(sec_str.split("/", 1)[0])
            if 1 <= base_num <= max_num:
                found.setdefault(prefix, set()).add(sec_str)
                masked_spans.append((rm.start(), rm.end()))

    labels: List[str] = []
    for prefix, _, _ in RELATED_LAW_SPECS:
        sec_set = found.get(prefix)
        if sec_set:
            for s in sorted(sec_set, key=_section_sort_key):
                labels.append(f"{prefix} มาตรา {s}")
    return labels, masked_spans


def extract_sections(
    text: str,
    *,
    doc_type: str = "",
    title: str = "",
    category: str = "",
) -> List[str]:
    """Extract cited statutory sections with strict namespace isolation.

    - For external related laws (`doc_type == 'กฎหมายที่เกี่ยวข้อง'`), every section is
      namespaced (e.g. `ป.พ.พ. มาตรา 383`, `ป.พ.พ. มาตรา 193/30`) so it NEVER collides
      with พ.ร.บ. จัดซื้อจัดจ้างฯ พ.ศ. 2560 sections (`มาตรา 1` - `มาตรา 132`).
    - For procurement documents, extracts พ.ร.บ. 2560 sections (`มาตรา 1`-`132`) AND
      any explicit external related-law citations (`ป.พ.พ. มาตรา ...`) without double-counting.
    """
    norm = thai_to_arabic_digits(text or "")

    if doc_type == "กฎหมายที่เกี่ยวข้อง":
        ns = detect_related_law_namespace(title, category)
        if ns is None:
            # Sub-regulations inside กฎหมายที่เกี่ยวข้อง (e.g. ระเบียบการเบิกเงิน 2562,
            # ระเบียบค่าใช้จ่ายในการฝึกอบรม 2549) use ข้อ rather than defining มาตรา;
            # extract only explicit citations to known external statutes.
            rel_labels, _ = _extract_related_law_citations(norm)
            return rel_labels
        max_num = 1755
        for prefix, limit_n, _ in RELATED_LAW_SPECS:
            if prefix == ns:
                max_num = limit_n
                break
        sec_set: set[str] = set()
        for m in _RELATED_SECTION_NUM_RE.finditer(norm):
            sec_str = m.group(1)
            base_num = int(sec_str.split("/", 1)[0])
            if 1 <= base_num <= max_num:
                sec_set.add(sec_str)
        return [f"{ns} มาตรา {s}" for s in sorted(sec_set, key=_section_sort_key)]

    related_labels, masked_spans = _extract_related_law_citations(norm)

    # Mask related-law section spans so e.g. "ตาม ป.พ.พ. มาตรา 8" is NOT misread as พ.ร.บ. มาตรา 8
    if masked_spans:
        chars = list(norm)
        for start, end in masked_spans:
            for idx in range(max(0, start), min(len(chars), end)):
                chars[idx] = " "
        proc_norm = "".join(chars)
    else:
        proc_norm = norm

    nums: set[int] = set()
    for m in _THAI_SECTION_RE.finditer(proc_norm):
        n = int(m.group(1))
        if 1 <= n <= 132:
            nums.add(n)
    for m in _EN_SECTION_RE.finditer(proc_norm):
        n = int(m.group(1))
        if 1 <= n <= 132:
            nums.add(n)

    procurement_labels = [f"มาตรา {n}" for n in sorted(nums)]
    return procurement_labels + related_labels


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
    """Deterministic, title-prioritized topic tagging with П.ร.บ. 2560 chapter isolation.

    Prevents:
      1. Passing boilerplate mentions (e.g. 'ผู้ประกอบการ ที่ปรึกษา หรือผู้ให้บริการ')
         from falsely tagging unrelated circulars as Consultant Hiring.
      2. Chapter 7 Consultant Hiring (มาตรา 69-78) and Chapter 8 Design/Supervision
         (มาตรา 79-92) from being mixed into Chapter 6 General Procurement Methods
         ('วิธีคัดเลือกและเชิญชวนทั่วไป' / 'วิธีเฉพาะเจาะจง', มาตรา 55-56).
    """
    norm_title = unicodedata.normalize("NFC", title or "").lower()
    norm_body = unicodedata.normalize("NFC", (body or "")[:4000]).lower()

    # Specific cues for consultant body matching so single boilerplate mentions don't trigger
    strong_body_cues: Dict[str, Tuple[str, ...]] = {
        "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา": (
            "จ้างที่ปรึกษา",
            "ขึ้นทะเบียนที่ปรึกษา",
            "ศูนย์ข้อมูลที่ปรึกษา",
            "ค่าจ้างที่ปรึกษา",
            "registration as consultants",
            "hiring of consultant",
        ),
        "งานจ้างออกแบบและควบคุมงานก่อสร้าง": (
            "งานจ้างออกแบบ",
            "ออกแบบหรือควบคุมงานก่อสร้าง",
            "ควบคุมงานก่อสร้าง",
            "อัตราค่าจ้างผู้ให้บริการ",
            "design or construction work supervision",
        ),
    }

    scored: List[Tuple[int, int, str]] = []
    for idx, topic in enumerate(CONTROLLED_TOPICS):
        kws = TOPIC_KEYWORDS.get(topic, ())
        if not kws:
            continue
        score = 0
        # Title match carries decisive weight
        if any(kw.lower() in norm_title for kw in kws):
            score += 10

        # Body matches
        body_kws = strong_body_cues.get(topic, kws)
        body_hits = 0
        for kw in body_kws:
            cnt = norm_body.count(kw.lower())
            if cnt > 0:
                body_hits += min(cnt, 3)

        # Require stronger evidence in body if not in title
        if topic in strong_body_cues:
            if body_hits >= 2:
                score += min(body_hits, 5)
        elif body_hits >= 1:
            score += min(body_hits, 4)

        if score > 0:
            scored.append((score, -idx, topic))

    scored.sort(reverse=True)
    matched = [topic for _, _, topic in scored]

    # Statutory Chapter Isolation (พ.ร.บ. 2560 หมวด 6 vs หมวด 7 vs หมวด 8):
    ch6_methods = {"วิธีคัดเลือกและเชิญชวนทั่วไป", "วิธีเฉพาะเจาะจง"}
    is_ch7_consultant = (
        ("ที่ปรึกษา" in norm_title or "consultant" in norm_title)
        and "วงเงินการจัดซื้อจัดจ้างพัสดุ" not in norm_title
    )
    is_ch8_design = (
        "ออกแบบหรือควบคุมงาน" in norm_title
        or "งานจ้างออกแบบ" in norm_title
        or "ควบคุมงานก่อสร้าง" in norm_title
        or "design or construction work supervision" in norm_title
    )

    if is_ch7_consultant:
        matched = [t for t in matched if t not in ch6_methods]
        if "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา" in matched:
            matched.remove("ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา")
        matched.insert(0, "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา")

    if is_ch8_design:
        matched = [
            t for t in matched
            if t not in ch6_methods and t != "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา"
        ]
        if "งานจ้างออกแบบและควบคุมงานก่อสร้าง" in matched:
            matched.remove("งานจ้างออกแบบและควบคุมงานก่อสร้าง")
        matched.insert(0, "งานจ้างออกแบบและควบคุมงานก่อสร้าง")

    if not matched:
        matched.append("แนวทางปฏิบัติและข้อหารือทั่วไป")
    return matched[:4]
