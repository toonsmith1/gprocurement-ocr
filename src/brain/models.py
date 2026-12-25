"""Core data models, controlled topic taxonomy, and helpers for Neuro-Link Brain."""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

# Controlled Thai Public Procurement Topic Taxonomy (Hub Neurons under 00_MOC/หัวข้อ/)
# Restricting AI + rule-based topics to this canonical list prevents fragmented graphs.
CONTROLLED_TOPICS: Tuple[str, ...] = (
    "วิธีเฉพาะเจาะจง",
    "วิธีคัดเลือกและเชิญชวนทั่วไป",
    "วงเงินจัดซื้อจัดจ้าง",
    "พัสดุที่รัฐต้องการส่งเสริมหรือสนับสนุน",
    "การขึ้นทะเบียนผู้ประกอบการ",
    "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา",
    "งานจ้างออกแบบและควบคุมงานก่อสร้าง",
    "ราคากลางและงานก่อสร้าง",
    "การตรวจรับพัสดุและผู้ตรวจรับ",
    "สัญญาและการบริหารสัญญา",
    "การทิ้งงาน",
    "การอุทธรณ์และร้องเรียน",
    "หน่วยงานของรัฐและขอบเขตบังคับใช้",
    "ข้อตกลงคุณธรรมและความโปร่งใส",
    "การจำหน่ายพัสดุและควบคุมพัสดุ",
    "การเช่าและการแลกเปลี่ยนพัสดุ",
    "ระบบ_e-GP_และวิธีการทางอิเล็กทรอนิกส์",
    "แนวทางปฏิบัติและข้อหารือทั่วไป",
)

CONTROLLED_TOPIC_SET = set(CONTROLLED_TOPICS)

THAI_DIGIT_TRANS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


def thai_to_arabic_digits(text: str) -> str:
    return (text or "").translate(THAI_DIGIT_TRANS)


def truncate_utf8_bytes(text: str, max_bytes: int) -> str:
    out: List[str] = []
    used = 0
    for ch in text:
        b = len(ch.encode("utf-8"))
        if used + b > max_bytes:
            break
        out.append(ch)
        used += b
    return "".join(out)


def make_canonical_note_name(title: str, uuid: str, *, max_bytes: int = 140) -> str:
    """Create a readable, collision-safe Obsidian note name (without .md).

    Preserves edition markers like '(ฉบับที่ 6)' and year 'พ.ศ. 2568' when truncating
    long Thai titles, and keeps UTF-8 byte length safely under Linux NAME_MAX (255 bytes).
    """
    clean = unicodedata.normalize("NFC", thai_to_arabic_digits(title or "")).strip()
    # Replace characters disallowed in Obsidian wikilinks or filesystems
    clean = re.sub(r'[\\/:*?"<>|#^\[\]|]+', " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" ._-")
    if not clean:
        clean = f"document_{uuid[:8]}"

    if len(clean.encode("utf-8")) <= max_bytes:
        return clean

    # Extract trailing metadata suffix we want to preserve if present
    suffix_parts: List[str] = []
    m_ed = re.search(r"(\(ฉบับที่\s*\d+\)|\(No\.\s*\d+\))", clean, re.IGNORECASE)
    if m_ed:
        suffix_parts.append(m_ed.group(1))
    m_yr = re.search(r"(พ\.ศ\.\s*\d{4}|B\.E\.\s*\d{4})", clean, re.IGNORECASE)
    if m_yr:
        suffix_parts.append(m_yr.group(1))
    if "(ยกเลิก)" in clean:
        suffix_parts.append("(ยกเลิก)")

    short_id = uuid.replace("-", "")[:6]
    suffix = (" " + " ".join(suffix_parts) if suffix_parts else "") + f" [{short_id}]"
    suffix_bytes = len(suffix.encode("utf-8"))
    budget = max(40, max_bytes - suffix_bytes)
    head = truncate_utf8_bytes(clean, budget).rstrip(" ._-")
    return f"{head}{suffix}"


def parse_markdown_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Split a Markdown file with YAML frontmatter into (metadata_dict, body_text)."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text
    yaml_block = "\n".join(lines[1:end_idx])
    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    try:
        meta = yaml.safe_load(yaml_block) or {}
        if not isinstance(meta, dict):
            meta = {}
    except yaml.YAMLError:
        meta = {}
    return meta, body


def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


DEFAULT_MIN_FISCAL_YEAR_CUTOFF_BE = 2570


def current_thai_fiscal_year_be(today: Optional[date] = None) -> int:
    """Return Thailand's current fiscal year in Buddhist Era (Oct 1 starts next FY)."""
    if today is None:
        bkk = timezone(timedelta(hours=7))
        today = datetime.now(bkk).date()
    return today.year + 544 if today.month >= 10 else today.year + 543


def default_fiscal_year_cutoff_be(today: Optional[date] = None) -> int:
    """Default cutoff FY (BE) below which '(ใช้เฉพาะปี)' circulars are implicitly cancelled."""
    return max(DEFAULT_MIN_FISCAL_YEAR_CUTOFF_BE, current_thai_fiscal_year_be(today))


@dataclass
class BrainConfig:
    project_root: Path
    output_dir: Path
    state_file: Path
    vault_dir: Path
    enrichment_cache_file: Path
    overrides_file: Optional[Path] = None
    changelog_file: Optional[Path] = None

    llm_provider: str = "typhoon"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.opentyphoon.ai/v1"
    llm_model: str = "typhoon-v2.5-30b-a3b-instruct"
    llm_delay: float = 1.5
    llm_max_retries: int = 3
    llm_timeout: int = 60

    no_ai: bool = False
    force_ai: bool = False
    limit: Optional[int] = None
    fiscal_year_cutoff_be: int = field(default_factory=default_fiscal_year_cutoff_be)
    ignore_english_translations: bool = True

    def __post_init__(self) -> None:
        if self.overrides_file is None:
            self.overrides_file = self.project_root / "state" / "legal_overrides.yaml"
        if self.changelog_file is None:
            self.changelog_file = self.project_root / "state" / "legal_changelog.json"


@dataclass
class Neuron:
    """One legal document node inside the Neuro-Link Brain."""

    id: str                  # Compact canonical ID, e.g. MR-2569-5fa2c834
    uuid: str                # gprocurement WCM UUID
    note_name: str           # Obsidian wikilink name (unique, without .md)
    title: str
    category: str
    doc_type: str            # พ.ร.บ. | กฎกระทรวง | ระเบียบ | ประกาศ | หนังสือเวียน | คู่มือ | กฎหมายที่เกี่ยวข้อง | เอกสารอื่น
    lang: str                # th | en
    status: str              # active | amended | superseded | cancelled
    doc_no: str
    doc_date: str
    year_be: Optional[int]
    edition: Optional[int]
    source_url: str
    source_filename: str
    source_md_path: Optional[str]
    pages: int
    content_hash: str
    body_markdown: str       # Full OCR text (empty for cancelled stub neurons)
    cancelled_reason: str = ""

    # Layer 1 (deterministic regex extraction)
    cites_sections: List[str] = field(default_factory=list)   # e.g. ["มาตรา 56", "ป.พ.พ. มาตรา 383"]
    cites_clauses: List[str] = field(default_factory=list)    # e.g. ["ข้อ 21", "ข้อ 79"]
    cites_circulars: List[str] = field(default_factory=list)  # e.g. ["ว 452"]

    # Layer 2 (AI enrichment + rule fallback)
    summary_1line: str = ""
    key_points: List[str] = field(default_factory=list)
    practical_notes: List[str] = field(default_factory=list)
    topics: List[str] = field(default_factory=list)           # From CONTROLLED_TOPICS
    effective_date: str = ""                                  # วันที่มีผลบังคับใช้ (ถ้ามีระบุชัด)
    amendment_details: List[str] = field(default_factory=list)  # ข้อ/มาตราที่แก้ไขหรือยกเลิกเฉพาะจุด
    ai_enriched: bool = False
    ai_model: str = ""

    # Typed Synapses (populated by AI + resolved bidirectionally in graph.py)
    amends: List[str] = field(default_factory=list)           # Neuron IDs this doc amends
    amended_by: List[str] = field(default_factory=list)       # Reverse 2-way link (chronological)
    supersedes: List[str] = field(default_factory=list)       # Neuron IDs this doc repeals/replaces
    superseded_by: List[str] = field(default_factory=list)    # Reverse 2-way link (chronological)
    related: List[str] = field(default_factory=list)          # Related / translation / clarification IDs

    # Legal Lifecycle Governance (overrides + cascade impact warnings)
    override_applied: bool = False
    override_reason: str = ""
    stale_warnings: List[Dict[str, str]] = field(default_factory=list)

    # Output path relative to vault root (set by vault_writer)
    vault_rel_path: str = ""
