"""Bidirectional synapse graph builder, status propagator, lifecycle tracker, and health auditor."""

from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml

from .extractor import (
    compute_content_hash,
    detect_doc_type,
    detect_language,
    extract_circular_refs,
    extract_clauses,
    extract_edition,
    extract_rule_topics,
    extract_sections,
    extract_year_be,
    make_neuron_id,
)
from .models import (
    BrainConfig,
    Neuron,
    make_canonical_note_name,
    parse_markdown_frontmatter,
    thai_to_arabic_digits,
    write_text_atomic,
)

logger = logging.getLogger(__name__)

_WCM_UUID_RE = re.compile(
    r"/wps/wcm/connect/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/",
    re.IGNORECASE,
)
_PLAIN_UUID_RE = re.compile(
    r"\b([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b",
    re.IGNORECASE,
)
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _parse_cancelled_index_md(index_path: Path) -> List[Dict[str, str]]:
    """Parse output/CANCELLED_INDEX.md (both legacy 6-col and new 8-col formats).

    Allows build_brain.py running from Google Drive (gprocurement-ocr/CANCELLED_INDEX.md)
    to detect both initially skipped and retroactively revoked documents without needing
    Seedhost's local state/processed.json.
    """
    if not index_path.exists():
        return []
    records: List[Dict[str, str]] = []
    try:
        lines = index_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []

    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|") or stripped.startswith("|---") or stripped.startswith("| #"):
            continue
        # Split markdown table cells while tolerating escaped pipes \|
        raw_cells = re.split(r"(?<!\\)\|", stripped.strip("|"))
        cells = [c.replace("\\|", "|").strip() for c in raw_cells]
        if len(cells) < 6 or not cells[0].isdigit():
            continue

        if len(cells) >= 8:
            # New 8-col format: # | วันที่พบ | สถานะ | หมวด | ชื่อเรื่อง | เหตุผลที่ข้าม | UUID | ลิงก์ PDF ต้นฉบับ
            detected_date = cells[1]
            row_status = cells[2].strip("` ")
            category = cells[3]
            title = cells[4]
            reason = cells[5]
            uuid_cell = cells[6].strip("` ")
            link_cell = cells[7]
        else:
            # Legacy 6-col format: # | วันที่พบ | หมวด | ชื่อเรื่อง | เหตุผลที่ข้าม | ลิงก์ PDF ต้นฉบับ
            detected_date = cells[1]
            row_status = "skipped_cancelled"
            category = cells[2]
            title = cells[3]
            reason = cells[4]
            uuid_cell = ""
            link_cell = cells[5]

        m_link = _MD_LINK_RE.search(link_cell)
        pdf_url = m_link.group(1).strip() if m_link else ""

        uuid = ""
        if uuid_cell:
            m_u = _PLAIN_UUID_RE.search(uuid_cell)
            uuid = m_u.group(1).lower() if m_u else uuid_cell.lower()
        if not uuid and pdf_url:
            m_u = _WCM_UUID_RE.search(pdf_url)
            if m_u:
                uuid = m_u.group(1).lower()
        if not uuid:
            continue

        records.append(
            {
                "uuid": uuid,
                "status": row_status or "skipped_cancelled",
                "category": category or "uncategorized",
                "title": title or uuid,
                "reason": reason or "ยกเลิก",
                "pdf_url": pdf_url,
                "detected_at": detected_date,
            }
        )
    return records


def load_neurons_from_project(config: BrainConfig) -> List[Neuron]:
    """Load all OCR .md outputs + merge cancelled/revoked records from CANCELLED_INDEX.md & state/processed.json."""
    neurons: List[Neuron] = []
    by_uuid: Dict[str, Neuron] = {}
    used_note_names: Set[str] = set()

    def _unique_note_name(title: str, uuid: str) -> str:
        base = make_canonical_note_name(title, uuid)
        if base not in used_note_names:
            used_note_names.add(base)
            return base
        dedup = f"{base} [{uuid.replace('-', '')[:6]}]"
        used_note_names.add(dedup)
        return dedup

    # 1. Load OCR-converted Markdown files under output/<category>/*.md
    if config.output_dir.exists():
        for md_path in sorted(config.output_dir.rglob("*.md")):
            # Skip root index files like output/CANCELLED_INDEX.md
            if md_path.parent == config.output_dir:
                continue
            # Skip internal staging/triage directories (e.g. _triage/, .hidden/)
            rel_parts = md_path.relative_to(config.output_dir).parts[:-1]
            if any(part.startswith(("_", ".")) for part in rel_parts):
                continue
            raw = md_path.read_text(encoding="utf-8")
            meta, body = parse_markdown_frontmatter(raw)
            if "part" in meta and "total_parts" in meta:
                continue

            uuid = str(meta.get("uuid") or "").strip().lower()
            if not uuid:
                uuid = md_path.stem
            if uuid in by_uuid:
                continue

            title = str(meta.get("title") or md_path.stem).strip()
            category = str(meta.get("category") or md_path.parent.name).strip()
            doc_no = str(meta.get("doc_no") or "").strip()
            doc_date = str(meta.get("doc_date") or "").strip()
            source_url = str(meta.get("source_url") or "").strip()
            source_filename = str(meta.get("source_filename") or "").strip()
            pages = int(meta.get("pages") or 1)

            doc_type = detect_doc_type(title, category)
            lang = detect_language(title, body)
            year_be = extract_year_be(
                title,
                doc_date,
                body,
                prefer_doc_date=(
                    doc_type in {"หนังสือเวียน", "คำวินิจฉัยอุทธรณ์", "ข้อหารือ กวจ.", "บทวิเคราะห์และคู่มือ"}
                ),
            )
            edition = extract_edition(title, body)
            neuron_id = make_neuron_id(doc_type, year_be, uuid)
            note_name = _unique_note_name(title, uuid)

            full_text = f"{title}\n{body}"
            sections = extract_sections(full_text, doc_type=doc_type, title=title, category=category)
            clauses = extract_clauses(full_text, doc_type)
            circulars = extract_circular_refs(full_text, own_doc_no=doc_no)
            topics = extract_rule_topics(title, body)

            try:
                rel_src = str(md_path.relative_to(config.project_root))
            except ValueError:
                rel_src = str(md_path)

            neuron = Neuron(
                id=neuron_id,
                uuid=uuid,
                note_name=note_name,
                title=title,
                category=category,
                doc_type=doc_type,
                lang=lang,
                status="active",
                doc_no=doc_no,
                doc_date=doc_date,
                year_be=year_be,
                edition=edition,
                source_url=source_url,
                source_filename=source_filename,
                source_md_path=rel_src,
                pages=pages,
                content_hash=compute_content_hash(title, body),
                body_markdown=body,
                cites_sections=sections,
                cites_clauses=clauses,
                cites_circulars=circulars,
                topics=topics,
            )
            neurons.append(neuron)
            by_uuid[uuid] = neuron

    # 2. Collect cancelled & retroactively revoked entries from both CANCELLED_INDEX.md and state/processed.json
    cancelled_entries: Dict[str, Dict[str, str]] = {}

    for rec in _parse_cancelled_index_md(config.output_dir / "CANCELLED_INDEX.md"):
        cancelled_entries[rec["uuid"]] = rec

    if config.state_file.exists():
        try:
            state_data = json.loads(config.state_file.read_text(encoding="utf-8"))
            items = state_data.get("items", {}) if isinstance(state_data, dict) else {}
        except (json.JSONDecodeError, OSError):
            items = {}

        for uuid_key, entry in sorted(items.items()):
            if not isinstance(entry, dict):
                continue
            st = entry.get("status")
            if st not in {"skipped_cancelled", "revoked_after_ocr"}:
                continue
            uuid = str(entry.get("uuid") or uuid_key).strip().lower()
            cancelled_entries[uuid] = {
                "uuid": uuid,
                "status": str(st),
                "category": str(entry.get("category") or "uncategorized").strip(),
                "title": str(entry.get("title") or uuid).strip(),
                "doc_no": str(entry.get("doc_no") or "").strip(),
                "doc_date": str(entry.get("doc_date") or "").strip(),
                "pdf_url": str(entry.get("pdf_url") or "").strip(),
                "filename": str(entry.get("filename") or "").strip(),
                "reason": str(entry.get("reason") or "ยกเลิก").strip(),
            }

    for uuid, entry in sorted(cancelled_entries.items()):
        reason = entry.get("reason") or "ยกเลิก"
        if uuid in by_uuid:
            # Retroactive cancellation: flip status to cancelled while PRESERVING full OCR text for historical audit!
            existing = by_uuid[uuid]
            existing.status = "cancelled"
            existing.cancelled_reason = reason
            if not existing.summary_1line:
                existing.summary_1line = f"เอกสารถูกยกเลิกย้อนหลัง ({reason})"
            continue

        title = entry.get("title") or uuid
        category = entry.get("category") or "uncategorized"
        doc_no = entry.get("doc_no", "")
        doc_date = entry.get("doc_date", "")
        source_url = entry.get("pdf_url", "")
        source_filename = entry.get("filename", "")

        doc_type = detect_doc_type(title, category)
        lang = detect_language(title, "")
        year_be = extract_year_be(
            title,
            doc_date,
            "",
            prefer_doc_date=(
                doc_type in {"หนังสือเวียน", "คำวินิจฉัยอุทธรณ์", "ข้อหารือ กวจ.", "บทวิเคราะห์และคู่มือ"}
            ),
        )
        edition = extract_edition(title, "")
        neuron_id = make_neuron_id(doc_type, year_be, uuid)
        note_name = _unique_note_name(title, uuid)
        topics = extract_rule_topics(title, "")

        stub = Neuron(
            id=neuron_id,
            uuid=uuid,
            note_name=note_name,
            title=title,
            category=category,
            doc_type=doc_type,
            lang=lang,
            status="cancelled",
            doc_no=doc_no,
            doc_date=doc_date,
            year_be=year_be,
            edition=edition,
            source_url=source_url,
            source_filename=source_filename,
            source_md_path=None,
            pages=0,
            content_hash=compute_content_hash(title, reason),
            body_markdown="",
            cancelled_reason=reason,
            summary_1line=f"เอกสารถูกยกเลิกแล้ว ({reason})",
            topics=topics,
        )
        neurons.append(stub)
        by_uuid[uuid] = stub

    # 3. Load custom guides & analytical briefs under guides/*.md
    guides_dir = config.project_root / "guides"
    if guides_dir.exists():
        for md_path in sorted(guides_dir.glob("*.md")):
            raw = md_path.read_text(encoding="utf-8")
            meta, body = parse_markdown_frontmatter(raw)
            if not meta and not body.strip():
                continue

            g_id = str(meta.get("id") or f"GUIDE-{md_path.stem}").strip()
            uuid = str(meta.get("uuid") or g_id).strip().lower()
            if uuid in by_uuid:
                continue

            title = str(meta.get("title") or md_path.stem).strip()
            category = str(meta.get("category") or "02_บทวิเคราะห์และคู่มือ").strip()
            doc_type = str(meta.get("doc_type") or "บทวิเคราะห์และคู่มือ").strip()
            lang = str(meta.get("lang") or "th").strip()
            status = str(meta.get("status") or "active").strip()
            doc_no = str(meta.get("doc_no") or "").strip()
            doc_date = str(meta.get("doc_date") or meta.get("created_at") or "").strip()
            year_be = (
                int(meta["year_be"])
                if meta.get("year_be")
                else extract_year_be(title, doc_date, body, prefer_doc_date=True)
            )
            edition = int(meta["edition"]) if meta.get("edition") else None
            source_url = str(meta.get("source_url") or "").strip()
            source_filename = md_path.name
            note_name = md_path.stem
            summary_1line = str(meta.get("summary_1line") or "").strip()

            try:
                rel_src = str(md_path.relative_to(config.project_root))
            except ValueError:
                rel_src = str(md_path)

            raw_topics = meta.get("topics") or []
            if isinstance(raw_topics, str):
                raw_topics = [raw_topics]
            topics: List[str] = []
            for t in raw_topics:
                clean_t = str(t).strip().strip("[]").strip()
                if clean_t:
                    topics.append(clean_t)
            if not topics:
                topics = extract_rule_topics(title, body)

            raw_sections = meta.get("cites_sections") or []
            if isinstance(raw_sections, str):
                raw_sections = [raw_sections]
            sections: List[str] = []
            for s in raw_sections:
                clean_s = str(s).strip().strip("[]").replace("_", " ").strip()
                if clean_s:
                    sections.append(clean_s)
            if not sections:
                sections = extract_sections(f"{title}\n{body}", doc_type=doc_type, title=title, category=category)

            raw_clauses = meta.get("cites_clauses") or []
            if isinstance(raw_clauses, str):
                raw_clauses = [raw_clauses]
            clauses: List[str] = []
            for c in raw_clauses:
                clean_c = str(c).strip().strip("[]").replace("_", " ").strip()
                if clean_c:
                    clauses.append(clean_c)
            if not clauses:
                clauses = extract_clauses(f"{title}\n{body}", "หนังสือเวียน")

            raw_related = meta.get("related") or meta.get("related_laws") or []
            if isinstance(raw_related, str):
                raw_related = [raw_related]
            resolved_related: List[str] = []
            for r in raw_related:
                clean_r = str(r).strip().strip("[]").strip()
                m_hash = re.search(r"\[([0-9a-f]{6})\]", str(r).lower())
                found_id = None
                if m_hash:
                    h = m_hash.group(1)
                    for cand in neurons:
                        if cand.uuid.replace("-", "").startswith(h):
                            found_id = cand.id
                            break
                if not found_id:
                    for cand in neurons:
                        if cand.id == clean_r or cand.uuid == clean_r.lower() or cand.note_name == clean_r:
                            found_id = cand.id
                            break
                if found_id and found_id not in resolved_related:
                    resolved_related.append(found_id)

            g_neuron = Neuron(
                id=g_id,
                uuid=uuid,
                note_name=note_name,
                title=title,
                category=category,
                doc_type=doc_type,
                lang=lang,
                status=status,
                doc_no=doc_no,
                doc_date=doc_date,
                year_be=year_be,
                edition=edition,
                source_url=source_url,
                source_filename=source_filename,
                source_md_path=rel_src,
                pages=1,
                content_hash=compute_content_hash(title, body),
                body_markdown=body,
                summary_1line=summary_1line,
                topics=topics,
                cites_sections=sections,
                cites_clauses=clauses,
                related=resolved_related,
            )
            neurons.append(g_neuron)
            by_uuid[uuid] = g_neuron

    # Apply automatic implicit-cancellation rule for single-fiscal-year ('ใช้เฉพาะปี') circulars
    apply_fiscal_year_expiry_rules(neurons, cutoff_fiscal_year_be=config.fiscal_year_cutoff_be)

    # Sort deterministically: active first, Thai before English, newest year first
    neurons.sort(
        key=lambda n: (
            n.status in {"cancelled", "superseded"},
            n.lang != "th",
            -(n.year_be or 0),
            n.title,
        )
    )
    return neurons


_SINGLE_YEAR_ONLY_RE = re.compile(r"ใช้เฉพาะ\s*ปี")
_SCOPED_FY_RE = re.compile(
    r"(?:(?:ประจำ)?ปีงบประมาณ|เงินงบประมาณ|งบประมาณรายจ่าย(?:ประจำปี)?|สำหรับปี)\s*(?:พ\.ศ\.?\s*)?(2[56]\d{2})"
)
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def extract_scoped_fiscal_year_be(
    title: str,
    doc_date: str = "",
    body: str = "",
    fallback_year_be: Optional[int] = None,
) -> Optional[int]:
    """Determine the target Thai fiscal year (BE) of a single-year ('ใช้เฉพาะปี') circular.

    Priority:
      1. Explicit fiscal/budget year in title (e.g. 'ประจำปีงบประมาณ พ.ศ. 2569', 'เงินงบประมาณ พ.ศ. 2567')
      2. Explicit fiscal/budget year in the opening text of the document body
      3. Thai fiscal year derived from doc_date (Oct-Dec -> year_ad + 544; Jan-Sep -> year_ad + 543)
      4. Fallback to fallback_year_be
    """
    from .models import thai_to_arabic_digits

    norm_title = thai_to_arabic_digits(title or "")
    title_years = [int(m.group(1)) for m in _SCOPED_FY_RE.finditer(norm_title)]
    if title_years:
        return max(title_years)

    if body:
        norm_head = thai_to_arabic_digits(body[:2000])
        body_years = [int(m.group(1)) for m in _SCOPED_FY_RE.finditer(norm_head)]
        if body_years:
            return max(body_years)

    m_date = _ISO_DATE_RE.match((doc_date or "").strip())
    if m_date:
        year_ad = int(m_date.group(1))
        month = int(m_date.group(2))
        if 1900 <= year_ad <= 2200 and 1 <= month <= 12:
            return year_ad + 544 if month >= 10 else year_ad + 543

    if fallback_year_be and 2500 <= fallback_year_be <= 2699:
        return fallback_year_be
    return None


def apply_fiscal_year_expiry_rules(
    neurons: List[Neuron],
    cutoff_fiscal_year_be: int = 2570,
) -> int:
    """Implicitly cancel single-fiscal-year ('ใช้เฉพาะปี') documents scoped before cutoff_fiscal_year_be.

    Preserves full OCR body text for historical contract audit and leaves manual overrides
    in state/legal_overrides.yaml with highest precedence (applied later in build_brain.py).
    """
    expired_count = 0
    for n in neurons:
        if n.status in {"cancelled", "superseded"}:
            continue
        if n.doc_type in {"บทวิเคราะห์และคู่มือ", "กฎหมายที่เกี่ยวข้อง", "พ.ร.บ."}:
            continue
        if not _SINGLE_YEAR_ONLY_RE.search(n.title or ""):
            continue

        fy = extract_scoped_fiscal_year_be(
            title=n.title,
            doc_date=n.doc_date,
            body=n.body_markdown,
            fallback_year_be=n.year_be,
        )
        if fy is not None and fy < cutoff_fiscal_year_be:
            n.status = "cancelled"
            n.cancelled_reason = (
                f"ยกเลิกโดยปริยาย (หนังสือใช้เฉพาะปีงบประมาณ พ.ศ. {fy} "
                f"ซึ่งน้อยกว่าปีงบประมาณ พ.ศ. {cutoff_fiscal_year_be})"
            )
            if not n.summary_1line:
                n.summary_1line = f"ยกเลิกโดยปริยาย — หนังสือใช้เฉพาะปีงบประมาณ พ.ศ. {fy}"
            expired_count += 1

    if expired_count:
        logger.info(
            "Implicitly cancelled %d single-fiscal-year ('ใช้เฉพาะปี') neuron(s) with FY < %d",
            expired_count,
            cutoff_fiscal_year_be,
        )
    return expired_count


_FULL_REPEAL_RE = re.compile(
    r"(?:ให้ยกเลิก(?:ความใน)?\s*(?:กฎกระทรวง|ระเบียบ|ประกาศ|หนังสือ|แนวทางปฏิบัติ)|"
    r"ขอยกเลิก(?:หนังสือ|แนวทางปฏิบัติ)|"
    r"ให้ใช้แนวทางปฏิบัติตามหนังสือ(?:ฉบับ)?นี้แทน|"
    r"ยกเลิก(?:กฎกระทรวง|ระเบียบ|ประกาศ|หนังสือ)[^。\n]{0,80}?ทั้งฉบับ|"
    r"\b(?:is|are)\s+hereby\s+repealed\b)",
    re.IGNORECASE,
)


def _chrono_key(n: Neuron) -> Tuple[int, str, int, str]:
    return (n.year_be or 0, (n.doc_date or "")[:10], n.edition or 0, n.id)


def _is_strictly_older(src: Neuron, tgt: Neuron) -> bool:
    """Return True if src is chronologically older than tgt (cannot amend/supersede a newer law)."""
    if src.doc_date and tgt.doc_date and len(src.doc_date) >= 10 and len(tgt.doc_date) >= 10:
        if src.doc_date[:10] < tgt.doc_date[:10]:
            return True
        if src.doc_date[:10] > tgt.doc_date[:10]:
            return False
    if src.year_be and tgt.year_be:
        if src.year_be < tgt.year_be:
            return True
        if src.year_be > tgt.year_be:
            return False
    # Same year: base edition (None or 1) cannot amend/supersede a higher edition
    src_ed = src.edition or 1
    tgt_ed = tgt.edition or 1
    return src_ed < tgt_ed


def _has_full_repeal_clause(neuron: Neuron) -> bool:
    """Check whether neuron's text actually contains a full-document repeal clause (not just clause edit)."""
    body = neuron.body_markdown or ""
    # Strip clause-only repeal phrases like "ให้ยกเลิกความในข้อ..." before checking
    stripped = re.sub(r"ให้ยกเลิกความใน(?:ข้อ|วรรค|มาตรา|\()", "", body)
    return bool(_FULL_REPEAL_RE.search(stripped))


def _shares_topic(a: Neuron, b: Neuron) -> bool:
    return bool(set(a.topics).intersection(b.topics))


def _normalize_law_family(title: str) -> str:
    """Strip edition/year/cancelled suffixes to match laws in the same statutory family."""
    t = re.sub(r"[\s\u200b]+", "", (title or "").lower())
    t = re.sub(r"\(ฉบับที่\d+\)", "", t)
    t = re.sub(r"\(no\.\d+\)", "", t)
    t = re.sub(r"\(ยกเลิก\)", "", t)
    t = re.sub(r"พ\.ศ\.\d{4}", "", t)
    t = re.sub(r"b\.e\.\d{4}(\(a\.d\.\d{4}\))?", "", t)
    t = re.sub(r"^(กฎกระทรวง|ระเบียบกระทรวงการคลังว่าด้วย)", r"\1", t)
    return t.strip("()[]-., ")


def _same_law_family(a: Neuron, b: Neuron) -> bool:
    if a.lang != b.lang or a.doc_type != b.doc_type:
        return False
    fa = _normalize_law_family(a.title)
    fb = _normalize_law_family(b.title)
    if len(fa) < 16 or len(fb) < 16:
        return False
    return fa == fb or (fa in fb and len(fa) >= len(fb) * 0.72) or (fb in fa and len(fb) >= len(fa) * 0.72)


_WO_CONTEXT_RE = re.compile(r"ว\s*(\d{1,4})\b")
_YEAR_IN_CTX_RE = re.compile(r"(25[5-7]\d)")
_REPEAL_NEAR_WO_RE = re.compile(
    r"(?:ให้ยกเลิก|ขอยกเลิก|ยกเลิกแนวทางปฏิบัติ|ยกเลิกหนังสือ|ยกเลิกความในหนังสือ)",
    re.IGNORECASE,
)


def discover_deterministic_synapses(neurons: List[Neuron]) -> Dict[str, int]:
    """Discover high-precision legal relationships directly from document citations & structure.

    Layers:
      1. Law-family amendments (edition >= 2 -> base edition of same law family)
      2. Circular-to-circular `ว XXX` citation & explicit repeal resolution (with year/topic disambiguation)
      3. Circular -> core statutory anchors (ระเบียบ 2560, specific กฎกระทรวง, พ.ร.บ. 2560)
      4. Sibling circular shared rare-clause links (top-3 closest peers sharing rare ข้อ XX + primary topic)
    """
    from .models import thai_to_arabic_digits

    counts = {
        "family_amends": 0,
        "circular_citations": 0,
        "circular_repeals": 0,
        "core_law_anchors": 0,
        "sibling_clause_links": 0,
        "sibling_section_links": 0,
        "related_law_links": 0,
        "appeal_case_links": 0,
        "consultation_links": 0,
    }

    def _add_unique(lst: List[str], val: str) -> bool:
        if val not in lst:
            lst.append(val)
            return True
        return False

    # 1. Law-family chronological amendment links (e.g., ระเบียบ ฉบับที่ 2/3 -> ระเบียบ พ.ศ. 2560,
    #    and external multi-edition regulations in กฎหมายที่เกี่ยวข้อง)
    amendable_types = {"กฎกระทรวง", "ระเบียบ", "กฎหมายที่เกี่ยวข้อง"}
    base_candidates = [
        n for n in neurons
        if n.doc_type in amendable_types and (n.edition is None or n.edition <= 1)
    ]
    for n in neurons:
        if n.doc_type not in amendable_types or not n.edition or n.edition < 2:
            continue
        for base in base_candidates:
            if base.id == n.id or _is_strictly_older(n, base):
                continue
            if _same_law_family(n, base):
                if _add_unique(n.amends, base.id):
                    counts["family_amends"] += 1

    # 2. Index circulars by their own ว-number (strictly from doc_no or header BEFORE 'อ้างถึง')
    by_wo: Dict[int, List[Neuron]] = defaultdict(list)
    own_wo_by_id: Dict[str, Set[int]] = {}
    for n in neurons:
        if n.lang != "th":
            continue
        own_nums: Set[int] = set()
        if n.doc_no:
            for m in _WO_CONTEXT_RE.finditer(thai_to_arabic_digits(n.doc_no)):
                own_nums.add(int(m.group(1)))
        if not own_nums:
            raw_head = thai_to_arabic_digits(f"{n.title}\n{(n.body_markdown or '')[:420]}")
            # Never read past 'อ้างถึง' when identifying the document's own number
            ref_idx = raw_head.find("อ้างถึง")
            if ref_idx != -1:
                raw_head = raw_head[:ref_idx]
            m_own = re.search(r"(?:ที่\s*กค[^/\n]{0,30}/|^\s*)ว\s*(\d{1,4})\b", raw_head)
            if m_own:
                own_nums.add(int(m_own.group(1)))
        own_wo_by_id[n.id] = own_nums
        if n.doc_type == "หนังสือเวียน":
            for num in own_nums:
                if n not in by_wo[num]:
                    by_wo[num].append(n)

    # Resolve ว XXX citations & explicit circular repeals
    for src in neurons:
        if src.lang != "th" or not src.body_markdown:
            continue
        norm_text = thai_to_arabic_digits(f"{src.title}\n{src.body_markdown}")
        own_nums = own_wo_by_id.get(src.id, set())
        seen_wo_in_src: Set[Tuple[int, Optional[int]]] = set()

        for m in _WO_CONTEXT_RE.finditer(norm_text):
            num = int(m.group(1))
            if num in own_nums or num not in by_wo:
                continue
            start_ctx = max(0, m.start() - 90)
            end_ctx = min(len(norm_text), m.end() + 75)
            before_ctx = norm_text[start_ctx : m.start()]
            after_ctx = norm_text[m.end() : end_ctx]
            m_yr = _YEAR_IN_CTX_RE.search(after_ctx)
            ctx_year = int(m_yr.group(1)) if m_yr else None

            ckey = (num, ctx_year)
            if ckey in seen_wo_in_src:
                continue
            seen_wo_in_src.add(ckey)

            cands = [
                t for t in by_wo[num]
                if t.id != src.id and t.lang == src.lang and not _is_strictly_older(src, t)
            ]
            if not cands:
                continue
            if ctx_year is not None:
                yr_cands = [t for t in cands if t.year_be == ctx_year]
                if yr_cands:
                    cands = yr_cands
            elif len(cands) > 1:
                # Disambiguate multi-year ว collisions using shared topic/section
                narrowed = [
                    t for t in cands
                    if _shares_topic(src, t) or bool(set(src.cites_sections).intersection(t.cites_sections))
                ]
                cands = narrowed if 0 < len(narrowed) <= 2 else []

            if not cands or len(cands) > 2:
                continue

            is_repeal = bool(_REPEAL_NEAR_WO_RE.search(before_ctx))
            for tgt in cands:
                if is_repeal and _is_strictly_older(tgt, src) and _shares_topic(src, tgt):
                    if _add_unique(src.supersedes, tgt.id):
                        counts["circular_repeals"] += 1
                else:
                    if _add_unique(src.related, tgt.id):
                        counts["circular_citations"] += 1

    # 3. Circular/Announcement/Manual -> Core Statutory Anchors (ระเบียบ 2560, Specific กฎกระทรวง, พ.ร.บ. 2560)
    thai_acts = [n for n in neurons if n.doc_type == "พ.ร.บ." and n.lang == "th" and n.status in {"active", "amended"}]
    primary_act = sorted(thai_acts, key=_chrono_key)[0] if thai_acts else None

    reg_2560 = next(
        (
            n for n in neurons
            if n.doc_type == "ระเบียบ"
            and n.lang == "th"
            and n.year_be == 2560
            and (n.edition is None or n.edition <= 1)
            and "ว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ" in n.title
        ),
        None,
    )

    # Active base Thai Ministerial Regulations matched by distinctive title cue phrases
    mr_anchor_cues: List[Tuple[str, Neuron]] = []
    mr_cue_patterns = (
        ("ส่งเสริมหรือสนับสนุน", "กฎกระทรวงกำหนดพัสดุและวิธีการจัดซื้อจัดจ้างพัสดุที่รัฐต้องการส่งเสริมหรือสนับสนุน"),
        ("ส่งเสริมหรือสนับสนุน", "กฎกระทรวงเรื่องพัสดุที่รัฐต้องการส่งเสริมหรือสนับสนุน"),
        ("วงเงินการจัดซื้อจัดจ้างพัสดุโดยวิธีเฉพาะเจาะจง", "กฎกระทรวงกำหนดวงเงิน"),
        ("กรณีการจัดซื้อจัดจ้างพัสดุโดยวิธีเฉพาะเจาะจง", "กฎกระทรวงกำหนดกรณีการจัดซื้อจัดจ้างพัสดุโดยวิธีเฉพาะเจาะจง"),
        ("การขึ้นทะเบียนที่ปรึกษา", "กฎกระทรวงกำหนดหลักเกณฑ์ วิธีการ และเงื่อนไขการขึ้นทะเบียนที่ปรึกษา"),
        ("ใช้สิทธิอุทธรณ์ไม่ได้", "กฎกระทรวงกำหนดเรื่องการจัดซื้อจัดจ้างกับหน่วยงานของรัฐที่ใช้สิทธิอุทธรณ์ไม่ได้"),
        ("อัตราค่าจ้างผู้ให้บริการงานจ้างออกแบบ", "กฎกระทรวงกำหนดอัตราค่าจ้างผู้ให้บริการงานจ้างออกแบบหรือควบคุมงานก่อสร้าง"),
        ("ผู้ที่มีสิทธิขอขึ้นทะเบียนผู้ประกอบการ", "กฎกระทรวงกำหนดหลักเกณฑ์เกี่ยวกับผู้ที่มีสิทธิขอขึ้นทะเบียนผู้ประกอบการ"),
        ("ลักษณะเป็นการทิ้งงาน", "กฎกระทรวงกำหนดการกระทำอันมีลักษณะเป็นการทิ้งงาน"),
        ("หน่วยงานอื่นเป็นหน่วยงานของรัฐ", "กฎกระทรวงกำหนดให้หน่วยงานอื่นเป็นหน่วยงานของรัฐ"),
    )
    active_all_mrs = sorted(
        [
            n for n in neurons
            if n.doc_type == "กฎกระทรวง"
            and n.lang == "th"
            and n.status in {"active", "amended"}
        ],
        key=_chrono_key,
        reverse=True,
    )
    active_base_mrs = [n for n in active_all_mrs if n.edition is None or n.edition <= 1]
    for title_sub, body_cue in mr_cue_patterns:
        match_mr = next((m for m in active_base_mrs if title_sub in m.title), None)
        if match_mr is None:
            match_mr = next((m for m in active_all_mrs if title_sub in m.title), None)
        if match_mr is not None:
            mr_anchor_cues.append((body_cue, match_mr))

    # Active Central Price Committee Announcement pillars (หลักเกณฑ์ราคากลางงานก่อสร้าง)
    active_price_docs = sorted(
        [
            n for n in neurons
            if n.lang == "th"
            and n.status in {"active", "amended"}
            and ("ราคากลาง" in n.category or n.doc_type in {"คู่มือ", "ประกาศ"})
        ],
        key=_chrono_key,
        reverse=True,
    )
    price_cue_patterns = (
        ("หลักเกณฑ์และวิธีการกำหนดราคากลางงานก่อสร้าง", "หลักเกณฑ์และวิธีการกำหนดราคากลางงานก่อสร้าง"),
        ("หลักเกณฑ์การคํานวณราคากลางงานก่อสร้างอาคาร", "งานก่อสร้างอาคาร"),
        ("หลักเกณฑ์การคำนวณราคากลางงานก่อสร้างอาคาร", "งานก่อสร้างอาคาร"),
        ("งานก่อสร้างทาง สะพาน และท่อเหลี่ยม", "งานก่อสร้างทาง สะพาน และท่อเหลี่ยม"),
        ("งานก่อสร้างชลประทาน", "งานก่อสร้างชลประทาน"),
        ("อัตราดอกเบี้ยเงินกู้สำหรับใช้เป็นเกณฑ์ในการคำนวณราคากลาง", "อัตราดอกเบี้ยเงินกู้สำหรับใช้เป็นเกณฑ์ในการคำนวณราคากลาง"),
    )
    price_anchor_cues: List[Tuple[str, Neuron]] = []
    for title_sub, body_cue in price_cue_patterns:
        match_p = next(
            (
                p for p in active_price_docs
                if title_sub in p.title
                and "สรุปสาระสำคัญ" not in p.title
                and p.category == "ประกาศ_ราคากลาง"
            ),
            None,
        )
        if match_p is not None:
            price_anchor_cues.append((body_cue, match_p))

    anchor_src_types = {"หนังสือเวียน", "ประกาศ", "คู่มือ"}
    for src in neurons:
        if src.lang != "th" or src.doc_type not in anchor_src_types or src.status in {"cancelled", "superseded"}:
            continue
        full_txt = f"{src.title}\n{(src.body_markdown or '')[:6000]}"

        # Link to ระเบียบกระทรวงการคลัง พ.ศ. 2560 when circular cites clauses or explicitly invokes it in title
        if reg_2560 is not None and (
            (src.cites_clauses and ("ระเบียบกระทรวงการคลัง" in full_txt or "ระเบียบฯ" in full_txt))
            or "ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้าง" in src.title
        ):
            if _add_unique(src.related, reg_2560.id):
                counts["core_law_anchors"] += 1

        # Link to specific active Ministerial Regulation explicitly mentioned in text
        for cue, mr_node in mr_anchor_cues:
            if cue in full_txt:
                if _add_unique(src.related, mr_node.id):
                    counts["core_law_anchors"] += 1

        # Link to active Central Price Committee Announcement pillars when explicitly referenced
        if "ราคากลาง" in full_txt:
            for cue, p_node in price_anchor_cues:
                if p_node.id != src.id and cue in full_txt:
                    if _add_unique(src.related, p_node.id):
                        counts["core_law_anchors"] += 1

        # Link to พ.ร.บ. 2560 if doc substantively interprets >= 2 distinct Act sections
        # (or >= 1 Act section when the title explicitly names พ.ร.บ. จัดซื้อจัดจ้างฯ)
        act_secs = [s for s in src.cites_sections if s.startswith("มาตรา ")]
        if primary_act is not None and (
            len(act_secs) >= 2
            or (
                len(act_secs) >= 1
                and (
                    "พระราชบัญญัติการจัดซื้อจัดจ้าง" in src.title
                    or "พ.ร.บ." in src.title
                )
            )
        ):
            if _add_unique(src.related, primary_act.id):
                counts["core_law_anchors"] += 1

    # 4a. Sibling Circular Shared Rare-Clause Discovery (capped at top-3 closest peers per circular)
    active_th_circs = [
        n for n in neurons
        if n.lang == "th" and n.doc_type == "หนังสือเวียน" and n.status in {"active", "amended"} and n.cites_clauses
    ]
    clause_df: Dict[str, int] = defaultdict(int)
    for c in active_th_circs:
        for cl in set(c.cites_clauses):
            clause_df[cl] += 1
    rare_clauses = {cl for cl, freq in clause_df.items() if 2 <= freq <= 8}

    peer_scores: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    for i in range(len(active_th_circs)):
        a = active_th_circs[i]
        a_rare = set(a.cites_clauses).intersection(rare_clauses)
        if not a_rare:
            continue
        a_primary = a.topics[0] if a.topics else ""
        for j in range(i + 1, len(active_th_circs)):
            b = active_th_circs[j]
            shared_rare = a_rare.intersection(b.cites_clauses)
            if not shared_rare:
                continue
            shared_topics = set(a.topics).intersection(b.topics)
            same_primary = bool(a_primary and b.topics and b.topics[0] == a_primary)
            if not (same_primary or len(shared_topics) >= 2):
                continue
            score = len(shared_rare) * 3 + len(shared_topics) * 2 + len(set(a.cites_sections).intersection(b.cites_sections))
            peer_scores[a.id].append((score, b.id))
            peer_scores[b.id].append((score, a.id))

    by_id_map = {n.id: n for n in neurons}
    for nid, scored_peers in peer_scores.items():
        scored_peers.sort(key=lambda x: (-x[0], x[1]))
        src = by_id_map[nid]
        for _, peer_id in scored_peers[:3]:
            if _add_unique(src.related, peer_id):
                counts["sibling_clause_links"] += 1

    # 4b. Sibling Circular Shared Rare-Section Discovery (พ.ร.บ. 2560 มาตรา, capped at top-3 peers)
    active_sec_circs = [
        n for n in neurons
        if n.lang == "th"
        and n.doc_type == "หนังสือเวียน"
        and n.status in {"active", "amended"}
        and any(s.startswith("มาตรา ") for s in n.cites_sections)
    ]
    sec_df: Dict[str, int] = defaultdict(int)
    for c in active_sec_circs:
        for s in {sec for sec in c.cites_sections if sec.startswith("มาตรา ")}:
            sec_df[s] += 1
    rare_secs = {s for s, freq in sec_df.items() if 2 <= freq <= 8}

    sec_peer_scores: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    for i in range(len(active_sec_circs)):
        a = active_sec_circs[i]
        a_rare = {s for s in a.cites_sections if s in rare_secs}
        if not a_rare:
            continue
        a_primary = a.topics[0] if a.topics else ""
        for j in range(i + 1, len(active_sec_circs)):
            b = active_sec_circs[j]
            shared_rare = a_rare.intersection(b.cites_sections)
            if not shared_rare:
                continue
            shared_topics = set(a.topics).intersection(b.topics)
            same_primary = bool(a_primary and b.topics and b.topics[0] == a_primary)
            if not (same_primary or len(shared_topics) >= 2):
                continue
            score = len(shared_rare) * 3 + len(shared_topics) * 2 + len(set(a.cites_clauses).intersection(b.cites_clauses))
            sec_peer_scores[a.id].append((score, b.id))
            sec_peer_scores[b.id].append((score, a.id))

    for nid, scored_peers in sec_peer_scores.items():
        scored_peers.sort(key=lambda x: (-x[0], x[1]))
        src = by_id_map[nid]
        for _, peer_id in scored_peers[:3]:
            if _add_unique(src.related, peer_id):
                counts["sibling_section_links"] += 1

    # 5. External Related Law & External Regulation Cross-Citations
    #    (covers both core procurement docs -> external laws AND external LAW <-> LAW statutory citations)
    from .extractor import RELATED_LAW_SPECS, detect_related_law_namespace

    external_reg_cues: Tuple[Tuple[str, re.Pattern[str]], ...] = (
        ("ว่าด้วยการเบิกเงินจากคลัง", re.compile(r"(?:การเบิกเงินจากคลัง|การเบิกจ่ายเงินจากคลัง|เก็บรักษาเงินและการนำเงินส่งคลัง)")),
        ("ก่อหนี้ผูกพันข้ามปีงบประมาณ", re.compile(r"ก่อหนี้ผูกพันข้ามปีงบประมาณ")),
        ("หลักการจำแนกประเภทรายจ่าย", re.compile(r"(?:หลักการจำแนกประเภทรายจ่าย|จำแนกประเภทรายจ่ายตามงบประมาณ|นร\s*0704\s*/\s*ว\s*(?:33|68))")),
        ("ว่าด้วยงานสารบรรณ", re.compile(r"(?:ระเบียบสำนักนายกรัฐมนตรีว่าด้วยงานสารบรรณ|ว่าด้วยงานสารบรรณ)")),
        ("ค่าใช้จ่ายในการฝึกอบรม", re.compile(r"(?:ค่าใช้จ่ายในการฝึกอบรม|การจัดงานและการประชุมระหว่างประเทศ)")),
    )

    related_law_neurons = [
        n
        for n in neurons
        if n.doc_type == "กฎหมายที่เกี่ยวข้อง" and n.status in {"active", "amended"}
    ]
    if related_law_neurons:
        rel_sec_index: Dict[str, List[str]] = defaultdict(list)
        rel_ns_map: Dict[str, List[Neuron]] = defaultdict(list)
        for rn in related_law_neurons:
            for sec in rn.cites_sections:
                rel_sec_index[sec].append(rn.id)
            ns = detect_related_law_namespace(rn.title, rn.category)
            if ns:
                rel_ns_map[ns].append(rn)

        # Base (edition <= 1) external regulation targets matched by title cue
        ext_reg_targets: List[Tuple[re.Pattern[str], Neuron]] = []
        base_rel_laws = sorted(
            [rn for rn in related_law_neurons if rn.edition is None or rn.edition <= 1],
            key=_chrono_key,
        )
        for title_sub, body_re in external_reg_cues:
            target_rn = next((rn for rn in base_rel_laws if title_sub in rn.title), None)
            if target_rn is not None:
                ext_reg_targets.append((body_re, target_rn))

        for src in neurons:
            if src.status in {"cancelled", "superseded"}:
                continue
            src_ns = detect_related_law_namespace(src.title, src.category) if src.doc_type == "กฎหมายที่เกี่ยวข้อง" else None
            matched_rel_ids: Set[str] = set()

            # 5a. Direct namespaced section match (highest precision: e.g. "ป.พ.พ. มาตรา 383")
            for sec in src.cites_sections:
                for rn_id in rel_sec_index.get(sec, ()):
                    if rn_id == src.id:
                        continue
                    rn = by_id_map.get(rn_id)
                    if rn is not None and src_ns and detect_related_law_namespace(rn.title, rn.category) == src_ns:
                        continue
                    matched_rel_ids.add(rn_id)

            # 5b. Explicit mention of any external Act or Regulation in body/title (never skipped after 5a)
            if src.body_markdown:
                body_sample = thai_to_arabic_digits(f"{src.title}\n{src.body_markdown[:12000]}")
                for prefix, _, law_re in RELATED_LAW_SPECS:
                    if prefix == src_ns or prefix not in rel_ns_map or not law_re.search(body_sample):
                        continue
                    # For multi-volume codes like ป.พ.พ. (6 volumes), require topic match unless section matched;
                    # for single-statute Acts (1-2 nodes), explicit statutory name mention is already high-precision.
                    cands = rel_ns_map[prefix]
                    for rn in cands:
                        if rn.id == src.id or _same_law_family(src, rn):
                            continue
                        if len(cands) <= 2 or _shares_topic(src, rn):
                            matched_rel_ids.add(rn.id)

                for body_re, target_rn in ext_reg_targets:
                    if target_rn.id == src.id or _same_law_family(src, target_rn):
                        continue
                    if body_re.search(body_sample):
                        matched_rel_ids.add(target_rn.id)

            for rn_id in sorted(matched_rel_ids):
                if _add_unique(src.related, rn_id):
                    counts["related_law_links"] += 1

    # 6. Appeal Case-Law Auto-Linker (คำวินิจฉัยอุทธรณ์ -> Core Appeal Laws, Guides & Issue Circulars)
    #    Automatically wires individual appeal rulings by title/body issue tags (TOR, ล็อกสเปค, พัสดุส่งเสริม,
    #    เกณฑ์ราคาประกอบเกณฑ์อื่น, ใช้สิทธิอุทธรณ์ไม่ได้, ม.114-119) so they never remain isolated and never
    #    consume the daily 06:00 AM core-law audit quota.
    appeal_neurons = [
        n for n in neurons
        if n.doc_type == "คำวินิจฉัยอุทธรณ์" and n.status in {"active", "amended"}
    ]
    if appeal_neurons:
        active_guides = [
            n for n in neurons
            if n.doc_type == "บทวิเคราะห์และคู่มือ" and n.status in {"active", "amended"}
        ]
        active_circs = [
            n for n in neurons
            if n.doc_type == "หนังสือเวียน" and n.status in {"active", "amended"}
        ]

        appeal_guide = next((g for g in active_guides if "อุทธรณ์" in g.title), None)
        non_appealable_mr = next((m for m in active_all_mrs if "ใช้สิทธิอุทธรณ์ไม่ได้" in m.title), None)
        promote_mr = next(
            (m for m in active_base_mrs if "ส่งเสริมหรือสนับสนุน" in m.title),
            next((m for m in active_all_mrs if "ส่งเสริมหรือสนับสนุน" in m.title), None),
        )
        tor_circ = next((c for c in active_circs if "ขอบเขตของงานทั้งโครงการ" in c.title), None)
        spec_lock_circ = next((c for c in active_circs if "สิ่งที่ไม่ใช่สาระสำคัญ" in c.title), None)
        promote_circ_78 = next(
            (c for c in active_circs if "ส่งเสริมหรือสนับสนุน" in c.title and "ว78" in thai_to_arabic_digits(c.doc_no).replace(" ", "")),
            None,
        )
        sme_circ_56 = next((c for c in active_circs if "SMEs" in c.title or "วิสาหกิจขนาดกลางและขนาดย่อม" in c.title), None)
        price_perf_circ = next((c for c in active_circs if "เกณฑ์ราคาประกอบเกณฑ์อื่น" in c.title), None)
        notify_circ = next((c for c in active_circs if "แบบแจ้งผลการจัดซื้อจัดจ้างและแบบแจ้งเหตุผล" in c.title), None)
        e_appeal_circ = next((c for c in active_circs if "อุทธรณ์ผ่านระบบอิเล็กทรอนิกส์" in c.title), None)
        price_master = next(
            (p for p in active_price_docs if "หลักเกณฑ์และวิธีการกำหนดราคากลางงานก่อสร้าง" in p.title and "สรุปสาระสำคัญ" not in p.title),
            None,
        )

        appeal_sec_set = {"มาตรา 8", "มาตรา 9", "มาตรา 114", "มาตรา 115", "มาตรา 116", "มาตรา 117", "มาตรา 118", "มาตรา 119"}
        for ap in appeal_neurons:
            ap_title = thai_to_arabic_digits(ap.title or "")
            ap_sample = thai_to_arabic_digits(f"{ap_title}\n{(ap.body_markdown or '')[:4500]}")
            ap_lower = ap_sample.lower()
            targets: List[str] = []

            if appeal_guide is not None:
                targets.append(appeal_guide.id)
            if primary_act is not None and (
                appeal_sec_set.intersection(ap.cites_sections) or "มาตรา 11" in ap_sample
            ):
                targets.append(primary_act.id)
            if reg_2560 is not None and (ap.cites_clauses or "ระเบียบกระทรวงการคลัง" in ap_sample):
                targets.append(reg_2560.id)

            if non_appealable_mr is not None and (
                "ใช้สิทธิอุทธรณ์ไม่ได้" in ap_title or "มาตรา 115" in ap_sample
            ):
                targets.append(non_appealable_mr.id)

            if e_appeal_circ is not None and (
                "เกินระยะเวลา" in ap_title or "มาตรา 117" in ap_sample or "อุทธรณ์ผ่านระบบ" in ap_sample
            ):
                targets.append(e_appeal_circ.id)

            if "tor" in ap_title.lower() or "ล็อกสเปค" in ap_title or "คุณลักษณะเฉพาะ" in ap_title:
                if tor_circ is not None:
                    targets.append(tor_circ.id)
                if spec_lock_circ is not None:
                    targets.append(spec_lock_circ.id)
            elif "ล็อกสเปค" in ap_sample or "สิ่งที่ไม่ใช่สาระสำคัญ" in ap_sample or "มาตรา 9" in ap.cites_sections:
                if spec_lock_circ is not None:
                    targets.append(spec_lock_circ.id)

            if "ส่งเสริม" in ap_title or "made in thailand" in ap_lower or "มิตรกับสิ่งแวดล้อม" in ap_sample or "sme" in ap_lower:
                if promote_mr is not None:
                    targets.append(promote_mr.id)
                if promote_circ_78 is not None and ("ว 78" in ap_sample or "ว78" in ap_sample or "made in thailand" in ap_lower or "ส่งเสริม" in ap_title):
                    targets.append(promote_circ_78.id)
                if sme_circ_56 is not None and ("sme" in ap_lower or "ว 56" in ap_sample or "ว56" in ap_sample):
                    targets.append(sme_circ_56.id)

            if price_perf_circ is not None and "เกณฑ์ราคาประกอบเกณฑ์อื่น" in ap_sample:
                targets.append(price_perf_circ.id)

            if notify_circ is not None and ("แจ้งเหตุผล" in ap_sample or "ว 189" in ap_sample or "ว189" in ap_sample):
                targets.append(notify_circ.id)

            if price_master is not None and "ราคากลาง" in ap_title:
                targets.append(price_master.id)

            for tid in dict.fromkeys(targets):
                if tid != ap.id and _add_unique(ap.related, tid):
                    counts["appeal_case_links"] += 1

    # 7. Consultation Rulings Auto-Linker (ข้อหารือ กวจ. -> Core Laws & Master Guides)
    #    Guarantees zero isolated consultation nodes by linking every Thai ข้อหารือ กวจ.
    #    to cited พ.ร.บ. 2560 / ระเบียบฯ 2560 and matching practical Master Guides.
    consult_neurons = [
        n for n in neurons
        if n.doc_type == "ข้อหารือ กวจ." and n.lang == "th" and n.status in {"active", "amended"}
    ]
    if consult_neurons:
        by_id_local: Dict[str, Neuron] = {n.id: n for n in neurons}
        guide_cues: Tuple[Tuple[str, Tuple[str, ...], Tuple[str, ...]], ...] = (
            (
                "GUIDE-CONTRACT-INSPECTION-2569",
                ("การตรวจรับพัสดุและผู้ตรวจรับ", "สัญญาและการบริหารสัญญา"),
                ("ตรวจรับ", "ค่าปรับ", "งดหรือลดค่าปรับ", "บอกเลิกสัญญา", "แก้ไขสัญญา", "ขยายระยะเวลา", "หลักประกันสัญญา"),
            ),
            (
                "GUIDE-COMMITTEES-RULES-2569",
                (),
                ("คณะกรรมการ", "มีส่วนได้เสีย", "แต่งตั้งคณะกรรมการ", "ข้อห้าม"),
            ),
            (
                "GUIDE-PARCELS-MANAGE-2569",
                ("การจำหน่ายพัสดุและควบคุมพัสดุ",),
                ("จำหน่ายพัสดุ", "ควบคุมพัสดุ", "ตรวจสอบพัสดุประจำปี", "ครุภัณฑ์ชำรุด"),
            ),
            (
                "GUIDE-SUB-CONTRACT-2569",
                (),
                ("จ้างช่วง", "ผู้รับจ้างช่วง"),
            ),
            (
                "GUIDE-ASSIGN-CLAIM-2562",
                (),
                ("โอนสิทธิเรียกร้อง", "รับโอนสิทธิ", "ผู้รับโอนสิทธิ"),
            ),
            (
                "GUIDE-APPEAL-CASELAW-2569",
                ("การอุทธรณ์และร้องเรียน",),
                ("อุทธรณ์", "tor", "ล็อกสเปค", "คุณลักษณะเฉพาะ"),
            ),
            (
                "GUIDE-ADMINCOURT-2560-2569",
                ("การอุทธรณ์และร้องเรียน", "สัญญาและการบริหารสัญญา"),
                ("ศาลปกครอง", "คำพิพากษา", "ล็อกสเปค", "บอกเลิกสัญญา"),
            ),
        )
        for cn in consult_neurons:
            cn_title = thai_to_arabic_digits(cn.title or "")
            cn_sample = thai_to_arabic_digits(f"{cn_title}\n{(cn.body_markdown or '')[:4500]}")
            cn_lower = cn_sample.lower()
            cn_topics = set(cn.topics)
            targets = []

            if primary_act is not None and (
                cn.cites_sections
                or "พระราชบัญญัติการจัดซื้อจัดจ้าง" in cn_sample
                or "พ.ร.บ.จัดซื้อจัดจ้าง" in cn_sample
                or "มาตรา " in cn_sample
            ):
                targets.append(primary_act.id)
            if reg_2560 is not None and (
                cn.cites_clauses
                or "ระเบียบกระทรวงการคลัง" in cn_sample
                or "ข้อ " in cn_sample
            ):
                targets.append(reg_2560.id)

            for gid, topic_match, kw_match in guide_cues:
                if gid not in by_id_local:
                    continue
                if any(t in cn_topics for t in topic_match) or any(kw in cn_lower for kw in kw_match):
                    targets.append(gid)

            if not targets:
                if reg_2560 is not None:
                    targets.append(reg_2560.id)
                elif primary_act is not None:
                    targets.append(primary_act.id)

            for tid in dict.fromkeys(targets):
                if tid != cn.id and _add_unique(cn.related, tid):
                    counts["consultation_links"] += 1

    logger.info(
        "Discovered deterministic synapses: family_amends=%d, circular_citations=%d, circular_repeals=%d, core_law_anchors=%d, sibling_clause_links=%d, sibling_section_links=%d, related_law_links=%d, appeal_case_links=%d, consultation_links=%d",
        counts["family_amends"],
        counts["circular_citations"],
        counts["circular_repeals"],
        counts["core_law_anchors"],
        counts["sibling_clause_links"],
        counts["sibling_section_links"],
        counts["related_law_links"],
        counts["appeal_case_links"],
        counts["consultation_links"],
    )
    return counts


def resolve_bidirectional_synapses(neurons: List[Neuron]) -> None:
    """Resolve 2-way links (amends<->amended_by, supersedes<->superseded_by, related<->related)
    with deterministic legal-logic guards, and propagate effective status.
    """
    by_id: Dict[str, Neuron] = {n.id: n for n in neurons}

    # Clear derived reverse links before recomputing cleanly
    for n in neurons:
        n.amended_by = []
        n.superseded_by = []

    def _add_unique(lst: List[str], val: str) -> None:
        if val not in lst:
            lst.append(val)

    for src in neurons:
        raw_amends = [tid for tid in dict.fromkeys(src.amends) if tid in by_id and tid != src.id]
        raw_supersedes = [tid for tid in dict.fromkeys(src.supersedes) if tid in by_id and tid != src.id]
        raw_related = [tid for tid in dict.fromkeys(src.related) if tid in by_id and tid != src.id]

        valid_amends: List[str] = []
        valid_supersedes: List[str] = []
        valid_related: List[str] = list(raw_related)

        # Validate supersedes edges with strict legal guards
        src_can_repeal = _has_full_repeal_clause(src) and (src.edition is None or src.edition <= 1)
        for tid in raw_supersedes:
            tgt = by_id[tid]
            # Cross-language links (EN <-> TH translation) are always 'related', never supersedes
            if src.lang != tgt.lang:
                _add_unique(valid_related, tid)
                continue
            # An older law can never supersede a newer law
            if _is_strictly_older(src, tgt):
                _add_unique(valid_related, tid)
                continue
            # Must share at least one legal topic or belong to the same statutory family
            if not (_shares_topic(src, tgt) or _same_law_family(src, tgt)):
                _add_unique(valid_related, tid)
                continue
            # Edition >= 2 amendments amend the base law rather than superseding the whole law
            if src.edition is not None and src.edition >= 2 and tgt.status != "cancelled":
                _add_unique(valid_amends, tid)
                continue
            # Require either explicit full-repeal clause OR target already marked cancelled on site
            if tgt.status == "cancelled" or src_can_repeal:
                _add_unique(valid_supersedes, tid)
            else:
                _add_unique(valid_related, tid)

        # Validate amends edges
        for tid in raw_amends:
            tgt = by_id[tid]
            if tid in valid_supersedes:
                continue
            if src.lang != tgt.lang:
                _add_unique(valid_related, tid)
                continue
            if _is_strictly_older(src, tgt):
                _add_unique(valid_related, tid)
                continue
            if not (_shares_topic(src, tgt) or _same_law_family(src, tgt)):
                _add_unique(valid_related, tid)
                continue
            _add_unique(valid_amends, tid)

        src.amends = valid_amends
        src.supersedes = valid_supersedes
        src.related = [tid for tid in valid_related if tid not in valid_amends and tid not in valid_supersedes]

    # Build reverse 2-way edges and propagate effective status
    for src in neurons:
        for target_id in src.amends:
            tgt = by_id[target_id]
            _add_unique(tgt.amended_by, src.id)
            if tgt.status == "active":
                tgt.status = "amended"

        for target_id in src.supersedes:
            tgt = by_id[target_id]
            _add_unique(tgt.superseded_by, src.id)
            if tgt.status in {"active", "amended"}:
                tgt.status = "superseded"

        for target_id in src.related:
            tgt = by_id[target_id]
            if src.id not in tgt.amends and src.id not in tgt.supersedes:
                _add_unique(tgt.related, src.id)

    # Link active/amended Thai subordinate laws (กฎกระทรวง / ระเบียบ) citing Act sections to the Thai parent Act
    thai_acts = [n for n in neurons if n.doc_type == "พ.ร.บ." and n.lang == "th" and n.status in {"active", "amended"}]
    if thai_acts:
        primary_act = sorted(thai_acts, key=_chrono_key)[0]
        for n in neurons:
            if (
                n.id != primary_act.id
                and n.lang == "th"
                and n.doc_type in {"กฎกระทรวง", "ระเบียบ"}
                and n.status in {"active", "amended"}
                and n.cites_sections
            ):
                _add_unique(n.related, primary_act.id)
                _add_unique(primary_act.related, n.id)

    # Sort amendment & supersession timelines chronologically (oldest -> newest)
    for n in neurons:
        if len(n.amended_by) > 1:
            n.amended_by.sort(key=lambda nid: _chrono_key(by_id[nid]))
        if len(n.superseded_by) > 1:
            n.superseded_by.sort(key=lambda nid: _chrono_key(by_id[nid]))


def apply_ignore_and_redirect_overrides(
    neurons: List[Neuron],
    overrides_file: Optional[Path],
    *,
    ignore_english_translations: bool = False,
) -> Tuple[List[Neuron], int]:
    """Remove neurons marked `ignore: true` in legal_overrides.yaml (and optionally all non-Thai translations)
    and redirect all their links when configured.

    Must run after AI enrichment (so cached links are populated) and before resolve_bidirectional_synapses.
    """
    overrides_map: Dict[str, Any] = {}
    if overrides_file is not None and overrides_file.exists():
        try:
            raw = yaml.safe_load(overrides_file.read_text(encoding="utf-8")) or {}
            if isinstance(raw, dict) and isinstance(raw.get("overrides"), dict):
                overrides_map = raw["overrides"]
        except (yaml.YAMLError, OSError) as exc:
            logger.warning("Failed reading legal overrides %s: %s", overrides_file, exc)

    by_id: Dict[str, Neuron] = {n.id: n for n in neurons}
    by_uuid: Dict[str, Neuron] = {n.uuid.lower(): n for n in neurons}
    by_short_uuid: Dict[str, Neuron] = {n.uuid.replace("-", "").lower()[:8]: n for n in neurons}

    def _resolve_ref(ref: str) -> Optional[Neuron]:
        key = str(ref).strip()
        hit = by_id.get(key) or by_uuid.get(key.lower())
        if hit is not None:
            return hit
        # Fallback: match 8-char hex UUID suffix (e.g. CIR-2560-8a1262b1 -> 8a1262b1)
        m_suf = re.search(r"-([0-9a-f]{8})$", key.lower())
        if m_suf:
            return by_short_uuid.get(m_suf.group(1))
        return None

    ignored_ids: Set[str] = set()
    redirect_map: Dict[str, str] = {}

    for key, spec in overrides_map.items():
        if not isinstance(spec, dict) or not spec.get("ignore"):
            continue
        neuron = _resolve_ref(key)
        if neuron is None:
            continue
        ignored_ids.add(neuron.id)
        redir_ref = str(spec.get("redirect_links_to") or "").strip()
        if redir_ref:
            tgt = _resolve_ref(redir_ref)
            if tgt is not None and tgt.id != neuron.id:
                redirect_map[neuron.id] = tgt.id

    auto_en_ignored = 0
    if ignore_english_translations:
        for n in neurons:
            if n.lang != "th" and n.id not in ignored_ids:
                ignored_ids.add(n.id)
                auto_en_ignored += 1

    if not ignored_ids:
        return neurons, 0

    def _add_unique(lst: List[str], val: str) -> None:
        if val not in lst:
            lst.append(val)

    # Carry outgoing links from ignored neurons onto the redirect target's neighbors
    for ig_id, tgt_id in redirect_map.items():
        ig_neuron = by_id[ig_id]
        tgt_neuron = by_id[tgt_id]
        for neighbor_id in ig_neuron.related + ig_neuron.amends + ig_neuron.supersedes:
            if neighbor_id in ignored_ids or neighbor_id == tgt_id or neighbor_id not in by_id:
                continue
            _add_unique(by_id[neighbor_id].related, tgt_id)
            _add_unique(tgt_neuron.related, neighbor_id)

    # Rewire incoming links on all kept neurons and drop references to ignored IDs
    kept: List[Neuron] = []
    for n in neurons:
        if n.id in ignored_ids:
            continue
        new_amends: List[str] = []
        new_supersedes: List[str] = []
        new_related: List[str] = []

        for tid in n.amends:
            if tid in ignored_ids:
                redir = redirect_map.get(tid)
                if redir and redir != n.id:
                    _add_unique(new_related, redir)
            else:
                _add_unique(new_amends, tid)

        for tid in n.supersedes:
            if tid in ignored_ids:
                redir = redirect_map.get(tid)
                if redir and redir != n.id:
                    _add_unique(new_related, redir)
            else:
                _add_unique(new_supersedes, tid)

        for tid in n.related:
            if tid in ignored_ids:
                redir = redirect_map.get(tid)
                if redir and redir != n.id:
                    _add_unique(new_related, redir)
            else:
                _add_unique(new_related, tid)

        n.amends = new_amends
        n.supersedes = new_supersedes
        n.related = new_related
        kept.append(n)

    logger.info("Ignored %d neuron(s) via legal_overrides.yaml (redirected=%d)", len(ignored_ids), len(redirect_map))
    return kept, len(ignored_ids)


def apply_legal_overrides(neurons: List[Neuron], overrides_file: Optional[Path]) -> int:
    """Apply authoritative manual overrides from state/legal_overrides.yaml (highest precedence).

    Returns number of overrides applied.
    """
    if overrides_file is None or not overrides_file.exists():
        return 0
    try:
        raw = yaml.safe_load(overrides_file.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError) as exc:
        logger.warning("Failed reading legal overrides %s: %s", overrides_file, exc)
        return 0

    overrides_map = raw.get("overrides") if isinstance(raw, dict) else None
    if not isinstance(overrides_map, dict) or not overrides_map:
        return 0

    by_id: Dict[str, Neuron] = {n.id: n for n in neurons}
    by_uuid: Dict[str, Neuron] = {n.uuid.lower(): n for n in neurons}
    by_short_uuid: Dict[str, Neuron] = {n.uuid.replace("-", "").lower()[:8]: n for n in neurons}

    def _resolve_ref(ref: str) -> Optional[Neuron]:
        key = str(ref).strip()
        hit = by_id.get(key) or by_uuid.get(key.lower())
        if hit is not None:
            return hit
        # Fallback: match 8-char hex UUID suffix (e.g. CIR-2569-163614f4 -> 163614f4)
        m_suf = re.search(r"-([0-9a-f]{8})$", key.lower())
        if m_suf:
            return by_short_uuid.get(m_suf.group(1))
        return None

    def _add_unique(lst: List[str], val: str) -> None:
        if val not in lst:
            lst.append(val)

    applied = 0
    valid_statuses = {"active", "amended", "superseded", "cancelled"}

    for key, spec in overrides_map.items():
        if not isinstance(spec, dict) or spec.get("ignore"):
            continue
        neuron = _resolve_ref(key)
        if neuron is None:
            logger.warning("Override key '%s' did not match any loaded neuron ID/UUID.", key)
            continue

        reason = str(spec.get("reason") or "").strip()
        if reason:
            neuron.override_reason = reason
            if spec.get("status") in {"cancelled", "superseded"}:
                neuron.cancelled_reason = reason

        if spec.get("effective_date"):
            neuron.effective_date = str(spec["effective_date"]).strip()

        if isinstance(spec.get("amendment_details"), list):
            for det in spec["amendment_details"]:
                text = str(det).strip()
                if text and text not in neuron.amendment_details:
                    neuron.amendment_details.append(text)

        # Apply explicit relation overrides with full 2-way sync
        for tgt_ref in spec.get("superseded_by") or []:
            repl = _resolve_ref(tgt_ref)
            if repl and repl.id != neuron.id:
                _add_unique(neuron.superseded_by, repl.id)
                _add_unique(repl.supersedes, neuron.id)
                if neuron.status in {"active", "amended"}:
                    neuron.status = "superseded"

        for tgt_ref in spec.get("supersedes") or []:
            old = _resolve_ref(tgt_ref)
            if old and old.id != neuron.id:
                _add_unique(neuron.supersedes, old.id)
                _add_unique(old.superseded_by, neuron.id)
                if old.status in {"active", "amended"}:
                    old.status = "superseded"

        for tgt_ref in spec.get("amended_by") or []:
            am = _resolve_ref(tgt_ref)
            if am and am.id != neuron.id:
                _add_unique(neuron.amended_by, am.id)
                _add_unique(am.amends, neuron.id)
                if neuron.status == "active":
                    neuron.status = "amended"

        for tgt_ref in spec.get("amends") or []:
            base = _resolve_ref(tgt_ref)
            if base and base.id != neuron.id:
                _add_unique(neuron.amends, base.id)
                _add_unique(base.amended_by, neuron.id)
                if base.status == "active":
                    base.status = "amended"

        explicit_status = str(spec.get("status") or "").strip().lower()
        if explicit_status in valid_statuses:
            neuron.status = explicit_status

        neuron.override_applied = True
        applied += 1

    # Re-sort timelines chronologically after overrides
    for n in neurons:
        if len(n.amended_by) > 1:
            n.amended_by.sort(key=lambda nid: _chrono_key(by_id[nid]))
        if len(n.superseded_by) > 1:
            n.superseded_by.sort(key=lambda nid: _chrono_key(by_id[nid]))

    return applied


def compute_cascade_stale_warnings(neurons: List[Neuron]) -> int:
    """Flag older active circulars, consultations & child amendments affected by newer legal changes.

    Non-destructive: never deletes or cancels old circulars/consultations automatically, but attaches
    structured stale_warnings (with severity="critical" | "warning") so humans and AI agents verify
    whether an interpretation still holds under the current law.
    """
    by_id: Dict[str, Neuron] = {n.id: n for n in neurons}
    for n in neurons:
        n.stale_warnings = []

    core_types = {"พ.ร.บ.", "กฎกระทรวง", "ระเบียบ", "ประกาศ"}
    changed_laws = [
        n
        for n in neurons
        if n.doc_type in core_types and (n.amended_by or n.superseded_by or n.status == "cancelled")
    ]

    # Map Thai circular short numbers ("ว 452") to matching circular neurons for Case 3
    circ_by_num: Dict[int, List[Neuron]] = {}
    thai_reg_2560 = next(
        (
            x
            for x in neurons
            if x.doc_type == "ระเบียบ"
            and x.lang == "th"
            and x.status in {"active", "amended"}
            and "กระทรวงการคลัง" in x.title
            and x.year_be == 2560
            and (x.edition is None or x.edition <= 1)
        ),
        None,
    )
    reg_2560_id = thai_reg_2560.id if thai_reg_2560 else ""
    reg_2560_title = thai_reg_2560.title if thai_reg_2560 else "ระเบียบกระทรวงการคลังฯ พ.ศ. 2560"

    for x in neurons:
        if x.doc_type == "หนังสือเวียน" and x.lang == "th":
            m_no = re.search(r"ว\.?\s*(\d{1,4})\b", thai_to_arabic_digits(x.doc_no or ""))
            if m_no:
                circ_by_num.setdefault(int(m_no.group(1)), []).append(x)

    legacy_2535_re = re.compile(r"ระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ.*(?:2535|๒๕๓๕)")
    covid_relief_re = re.compile(
        r"(?:ค่าปรับเป็นอัตราร้อยละ\s*0|มาตรการให้ความช่วยเหลือผู้ประกอบการ.*(?:โควิด|แพร่ระบาด)|"
        r"โรคติดเชื้อไวรัสโคโรนา.*(?:ช่วยเหลือ|ค่าปรับ|ขยายระยะเวลา))",
        re.IGNORECASE,
    )
    covid_circ_nums = {693, 171, 645}

    total_flagged = 0

    for n in neurons:
        if n.status not in {"active", "amended"}:
            continue

        seen_keys: Set[Tuple[str, str]] = set()

        # Case 1: Child amendment whose base law was later superseded/cancelled
        for base_id in n.amends:
            base = by_id.get(base_id)
            if base and base.status in {"superseded", "cancelled"}:
                repl_id = base.superseded_by[-1] if base.superseded_by else ""
                repl_title = by_id[repl_id].title if repl_id in by_id else ""
                key = (base.id, repl_id or "cancelled")
                if key not in seen_keys:
                    seen_keys.add(key)
                    n.stale_warnings.append(
                        {
                            "law_id": base.id,
                            "law_title": base.title,
                            "changer_id": repl_id,
                            "changer_title": repl_title,
                            "reason": "กฎหมายแม่บทที่ฉบับนี้แก้ไขเพิ่มเติมถูกยกเลิก/แทนที่แล้ว",
                            "severity": "critical",
                        }
                    )

        # Case 2: Older circular or consultation referencing a core law or clause changed later
        if n.doc_type in {"หนังสือเวียน", "ข้อหารือ กวจ."}:
            n_clauses = set(n.cites_clauses)
            n_sections = set(n.cites_sections)
            n_topics = set(n.topics)

            for law in changed_laws:
                if law.lang != n.lang:
                    continue
                changers = [
                    by_id[cid]
                    for cid in (law.superseded_by + law.amended_by)
                    if cid in by_id and _is_strictly_older(n, by_id[cid])
                ]
                if not changers:
                    continue

                direct_link = law.id in n.related
                shared_topics = bool(n_topics.intersection(law.topics))
                shared_sections = bool(n_sections.intersection(law.cites_sections))

                for ch in changers:
                    is_full_supersede = ch.id in law.superseded_by
                    shared_clauses = sorted(n_clauses.intersection(ch.cites_clauses))
                    shared_changer_topics = bool(n_topics.intersection(ch.topics))
                    trigger_reason = ""
                    if is_full_supersede and direct_link:
                        trigger_reason = "อ้างอิงกฎหมายแม่บทที่ถูกยกเลิก/แทนที่ภายหลัง"
                    elif is_full_supersede and shared_topics and shared_sections:
                        trigger_reason = "กฎหมายหลักในหัวข้อ/มาตราเดียวกันถูกยกเลิกแทนที่ภายหลัง"
                    elif shared_clauses and (shared_changer_topics or direct_link):
                        trigger_reason = f"มีการแก้ไขภายหลังในข้อเดียวกัน ({', '.join(shared_clauses[:4])})"
                    elif direct_link and shared_changer_topics and law.doc_type != "ระเบียบ":
                        trigger_reason = "อ้างอิงกฎหมายแม่บทที่มีการแก้ไขเพิ่มเติมภายหลังในหัวข้อเดียวกัน"

                    if trigger_reason:
                        key = (law.id, ch.id)
                        if key not in seen_keys:
                            seen_keys.add(key)
                            n.stale_warnings.append(
                                {
                                    "law_id": law.id,
                                    "law_title": law.title,
                                    "changer_id": ch.id,
                                    "changer_title": ch.title,
                                    "reason": trigger_reason,
                                    "severity": "critical" if is_full_supersede else "warning",
                                }
                            )

        # Case 3: Dedicated Auto-Staleness Radar for ข้อหารือ กวจ.
        if n.doc_type == "ข้อหารือ กวจ.":
            # (a) Directly linked cancelled/superseded circulars
            for rid in n.related:
                rel = by_id.get(rid)
                if rel and rel.doc_type == "หนังสือเวียน" and rel.status in {"cancelled", "superseded"}:
                    repl_id = rel.superseded_by[-1] if rel.superseded_by else ""
                    repl_title = by_id[repl_id].title if repl_id in by_id else ""
                    key = (rel.id, repl_id or "cancelled")
                    if key not in seen_keys:
                        seen_keys.add(key)
                        n.stale_warnings.append(
                            {
                                "law_id": rel.id,
                                "law_title": rel.title,
                                "changer_id": repl_id,
                                "changer_title": repl_title,
                                "reason": "อ้างอิงหนังสือเวียนที่ถูกยกเลิก/แทนที่แล้ว",
                                "severity": "critical",
                            }
                        )

            # (a2) Cited short circular numbers where ALL matching circulars are cancelled/superseded
            cited_nums: Set[int] = set()
            for c_ref in n.cites_circulars:
                m_c = re.search(r"ว\.?\s*(\d{1,4})\b", thai_to_arabic_digits(str(c_ref)))
                if not m_c:
                    continue
                c_num = int(m_c.group(1))
                cited_nums.add(c_num)
                matches = circ_by_num.get(c_num) or []
                if matches and all(m.status in {"cancelled", "superseded"} for m in matches):
                    dead_c = matches[0]
                    repl_id = dead_c.superseded_by[-1] if dead_c.superseded_by else ""
                    repl_title = by_id[repl_id].title if repl_id in by_id else ""
                    key = (dead_c.id, repl_id or "cancelled")
                    if key not in seen_keys:
                        seen_keys.add(key)
                        n.stale_warnings.append(
                            {
                                "law_id": dead_c.id,
                                "law_title": dead_c.title,
                                "changer_id": repl_id,
                                "changer_title": repl_title,
                                "reason": f"อ้างอิงหนังสือเวียน ว {c_num} ซึ่งถูกยกเลิก/แทนที่แล้ว",
                                "severity": "critical",
                            }
                        )

            # (b) Repealed ระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ พ.ศ. 2535
            title_norm = thai_to_arabic_digits(n.title or "")
            head_norm = thai_to_arabic_digits((n.body_markdown or "")[:3500])
            title_or_head = f"{title_norm}\n{head_norm}"
            if legacy_2535_re.search(title_or_head) and (
                legacy_2535_re.search(title_norm)
                or not re.search(r"(?:พระราชบัญญัติการจัดซื้อจัดจ้าง|พ\.ร\.บ\.จัดซื้อจัดจ้าง)", head_norm)
            ):
                key = ("LEGACY-REG-2535", reg_2560_id or "repealed")
                if key not in seen_keys:
                    seen_keys.add(key)
                    n.stale_warnings.append(
                        {
                            "law_id": "LEGACY-REG-2535",
                            "law_title": "ระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ พ.ศ. 2535 (ยกเลิกแล้ว)",
                            "changer_id": reg_2560_id,
                            "changer_title": reg_2560_title,
                            "reason": "อ้างอิงระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ พ.ศ. 2535 ซึ่งถูกยกเลิกแล้ว",
                            "severity": "critical",
                        }
                    )

            # (c) Expired COVID-19 temporary relief measures / circulars (ว 693, ว 171, ว 645)
            has_covid_circ = bool(cited_nums.intersection(covid_circ_nums)) or bool(
                re.search(r"ว\.?\s*(?:693|171|645)\b", title_or_head)
            )
            if covid_relief_re.search(title_or_head) or has_covid_circ:
                key = ("LEGACY-COVID-RELIEF", "expired")
                if key not in seen_keys:
                    seen_keys.add(key)
                    n.stale_warnings.append(
                        {
                            "law_id": "LEGACY-COVID-RELIEF",
                            "law_title": "มาตรการช่วยเหลือผู้ประกอบการช่วงโควิด-19 ชั่วคราว",
                            "changer_id": "",
                            "changer_title": "",
                            "reason": "เกี่ยวข้องกับมาตรการช่วยเหลือช่วงโควิด-19 ชั่วคราว (สิ้นสุดระยะเวลาบังคับใช้แล้ว)",
                            "severity": "critical",
                        }
                    )

        if n.stale_warnings:
            total_flagged += 1

    return total_flagged


def compute_and_record_changelog(
    prev_graph: Optional[Dict[str, Any]],
    current_graph: Dict[str, Any],
    changelog_file: Optional[Path],
    date_str: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Compare previous neuro_graph.json snapshot vs current graph and persist legal status transitions.

    Returns (today_events, full_history_newest_first).
    """
    history: List[Dict[str, Any]] = []
    if changelog_file is not None and changelog_file.exists():
        try:
            loaded = json.loads(changelog_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("events"), list):
                history = loaded["events"]
        except (json.JSONDecodeError, OSError):
            history = []

    prev_nodes = (prev_graph or {}).get("nodes") or {}
    curr_nodes = current_graph.get("nodes") or {}

    new_events: List[Dict[str, Any]] = []
    if isinstance(prev_nodes, dict) and prev_nodes:
        for nid, curr in curr_nodes.items():
            prev = prev_nodes.get(nid)
            if not isinstance(prev, dict):
                continue

            old_st = str(prev.get("status") or "")
            new_st = str(curr.get("status") or "")
            if old_st and new_st and old_st != new_st:
                new_events.append(
                    {
                        "date": date_str,
                        "event_type": "status_changed",
                        "neuron_id": nid,
                        "note_name": curr.get("note_name", ""),
                        "title": curr.get("title", ""),
                        "from_status": old_st,
                        "to_status": new_st,
                        "detail": curr.get("cancelled_reason")
                        or curr.get("override_reason")
                        or f"เปลี่ยนสถานะจาก {old_st} เป็น {new_st}",
                        "related_ids": list(curr.get("superseded_by") or curr.get("amended_by") or []),
                    }
                )

            old_am = set(prev.get("amended_by") or [])
            for aid in curr.get("amended_by") or []:
                if aid not in old_am:
                    am_node = curr_nodes.get(aid) or {}
                    new_events.append(
                        {
                            "date": date_str,
                            "event_type": "new_amendment",
                            "neuron_id": nid,
                            "note_name": curr.get("note_name", ""),
                            "title": curr.get("title", ""),
                            "from_status": old_st,
                            "to_status": new_st,
                            "detail": f"ถูกแก้ไขเพิ่มเติมโดย {am_node.get('title', aid)}",
                            "related_ids": [aid],
                        }
                    )

            old_sup = set(prev.get("superseded_by") or [])
            for sid in curr.get("superseded_by") or []:
                if sid not in old_sup:
                    sup_node = curr_nodes.get(sid) or {}
                    new_events.append(
                        {
                            "date": date_str,
                            "event_type": "new_supersession",
                            "neuron_id": nid,
                            "note_name": curr.get("note_name", ""),
                            "title": curr.get("title", ""),
                            "from_status": old_st,
                            "to_status": new_st,
                            "detail": f"ถูกยกเลิก/แทนที่โดย {sup_node.get('title', sid)}",
                            "related_ids": [sid],
                        }
                    )

            old_warn_ids = {
                (w.get("law_id", ""), w.get("changer_id", ""))
                for w in (prev.get("stale_warnings") or [])
                if isinstance(w, dict)
            }
            for w in curr.get("stale_warnings") or []:
                wkey = (w.get("law_id", ""), w.get("changer_id", ""))
                if wkey not in old_warn_ids:
                    new_events.append(
                        {
                            "date": date_str,
                            "event_type": "new_stale_warning",
                            "neuron_id": nid,
                            "note_name": curr.get("note_name", ""),
                            "title": curr.get("title", ""),
                            "from_status": old_st,
                            "to_status": new_st,
                            "detail": f"แจ้งเตือนผลกระทบลูกโซ่: {w.get('reason', '')} ({w.get('changer_title') or w.get('law_title', '')})",
                            "related_ids": [x for x in (w.get("changer_id"), w.get("law_id")) if x],
                        }
                    )

    # Deduplicate by (date, event_type, neuron_id, detail) so re-runs on the same day are idempotent
    existing_keys = {
        (e.get("date"), e.get("event_type"), e.get("neuron_id"), e.get("detail"))
        for e in history
        if isinstance(e, dict)
    }
    added = False
    for ev in new_events:
        ekey = (ev["date"], ev["event_type"], ev["neuron_id"], ev["detail"])
        if ekey not in existing_keys:
            history.append(ev)
            existing_keys.add(ekey)
            added = True

    if changelog_file is not None and (added or not changelog_file.exists()):
        write_text_atomic(
            changelog_file,
            json.dumps(
                {"version": 1, "updated_at": _now_iso(), "events": history},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
        )

    today_events = [e for e in history if isinstance(e, dict) and e.get("date") == date_str]
    history_newest = list(reversed(history))
    return today_events, history_newest


def build_neuro_graph_json(neurons: List[Neuron]) -> Dict[str, Any]:
    """Build compact machine-readable Neuro-Link graph for AI traversal (zero vector DB)."""
    by_id = {n.id: n for n in neurons}

    status_counts: Dict[str, int] = defaultdict(int)
    type_counts: Dict[str, int] = defaultdict(int)
    topic_hubs: Dict[str, Dict[str, List[str]]] = defaultdict(lambda: {"active": [], "inactive": []})
    section_hubs: Dict[str, Dict[str, List[str]]] = defaultdict(lambda: {"active": [], "inactive": []})
    year_hubs: Dict[str, Dict[str, List[str]]] = defaultdict(lambda: {"active": [], "inactive": []})

    total_doc_synapses = 0
    orphan_ids: List[str] = []
    needs_review_ids: List[str] = []

    nodes_payload: Dict[str, Dict[str, Any]] = {}
    for n in neurons:
        status_counts[n.status] += 1
        type_counts[n.doc_type] += 1
        bucket = "active" if n.status in {"active", "amended"} else "inactive"

        for t in n.topics:
            topic_hubs[t][bucket].append(n.id)
        for s in n.cites_sections:
            section_hubs[s][bucket].append(n.id)
        if n.year_be:
            year_hubs[str(n.year_be)][bucket].append(n.id)

        synapse_count = (
            len(n.amends)
            + len(n.amended_by)
            + len(n.supersedes)
            + len(n.superseded_by)
            + len(n.related)
            + len(n.cites_sections)
            + len(n.topics)
        )
        total_doc_synapses += synapse_count
        if not n.topics and not n.cites_sections and not n.amends and not n.supersedes and not n.related:
            orphan_ids.append(n.id)
        if n.stale_warnings:
            needs_review_ids.append(n.id)

        nodes_payload[n.id] = {
            "id": n.id,
            "uuid": n.uuid,
            "note_name": n.note_name,
            "title": n.title,
            "vault_path": n.vault_rel_path,
            "category": n.category,
            "doc_type": n.doc_type,
            "lang": n.lang,
            "status": n.status,
            "doc_no": n.doc_no,
            "doc_date": n.doc_date,
            "effective_date": n.effective_date,
            "year_be": n.year_be,
            "edition": n.edition,
            "pages": n.pages,
            "source_url": n.source_url,
            "summary_1line": n.summary_1line,
            "key_points": n.key_points,
            "practical_notes": n.practical_notes,
            "amendment_details": n.amendment_details,
            "cancelled_reason": n.cancelled_reason,
            "override_applied": n.override_applied,
            "override_reason": n.override_reason,
            "stale_warnings": n.stale_warnings,
            "topics": n.topics,
            "cites_sections": n.cites_sections,
            "cites_clauses": n.cites_clauses,
            "cites_circulars": n.cites_circulars,
            "amends": n.amends,
            "amended_by": n.amended_by,
            "supersedes": n.supersedes,
            "superseded_by": n.superseded_by,
            "related": n.related,
            "ai_enriched": n.ai_enriched,
            "ai_model": n.ai_model,
        }

    # Sort sections: พ.ร.บ. 2560 sections numerically first, then namespaced external laws
    def _sec_sort_key(sec_label: str) -> Tuple[int, str, int, int]:
        parts = sec_label.split()
        if len(parts) == 2 and parts[0] == "มาตรา" and parts[1].isdigit():
            return (0, "", int(parts[1]), 0)
        prefix = parts[0] if parts else sec_label
        last = parts[-1] if parts else ""
        if "/" in last:
            a, b = last.split("/", 1)
            if a.isdigit() and b.isdigit():
                return (1, prefix, int(a), int(b))
        if last.isdigit():
            return (1, prefix, int(last), 0)
        return (2, sec_label, 9999, 0)

    # Keep all พ.ร.บ. 2560 section hubs; for namespaced external laws (e.g. ป.พ.พ. มาตรา ...),
    # materialize a hub only when >= 2 documents reference that section (keeps 00_MOC/มาตรา/ crisp).
    filtered_section_hubs = {
        k: v
        for k, v in section_hubs.items()
        if k.startswith("มาตรา ") or (len(v["active"]) + len(v["inactive"]) >= 2)
    }
    sorted_sections = {k: filtered_section_hubs[k] for k in sorted(filtered_section_hubs.keys(), key=_sec_sort_key)}
    mat_sec_set = set(filtered_section_hubs.keys())
    for nid, payload in nodes_payload.items():
        if payload.get("doc_type") == "กฎหมายที่เกี่ยวข้อง":
            payload["cites_sections"] = [s for s in payload["cites_sections"] if s in mat_sec_set]
    sorted_topics = {
        k: topic_hubs[k]
        for k in sorted(topic_hubs.keys(), key=lambda t: (-len(topic_hubs[t]["active"]), t))
    }
    sorted_years = {
        k: year_hubs[k]
        for k in sorted(year_hubs.keys(), key=lambda y: int(y), reverse=True)
    }

    superseded_chains = [
        {
            "old_id": n.id,
            "old_title": n.title,
            "old_status": n.status,
            "replaced_by": [
                {
                    "id": rid,
                    "title": by_id[rid].title,
                    "year_be": by_id[rid].year_be,
                    "effective_date": by_id[rid].effective_date,
                }
                for rid in n.superseded_by
                if rid in by_id
            ],
        }
        for n in neurons
        if n.superseded_by
    ]

    amendment_chains = [
        {
            "base_id": n.id,
            "base_title": n.title,
            "amended_by": [
                {
                    "id": aid,
                    "title": by_id[aid].title,
                    "year_be": by_id[aid].year_be,
                    "effective_date": by_id[aid].effective_date,
                    "amendment_details": by_id[aid].amendment_details,
                }
                for aid in n.amended_by
                if aid in by_id
            ],
        }
        for n in neurons
        if n.amended_by
    ]

    return {
        "version": 2,
        "built_at": _now_iso(),
        "meta": {
            "total_neurons": len(neurons),
            "ai_enriched_count": sum(1 for n in neurons if n.ai_enriched),
            "total_synapses": total_doc_synapses,
            "topic_hubs_count": len(sorted_topics),
            "section_hubs_count": len(sorted_sections),
            "year_hubs_count": len(sorted_years),
            "needs_review_count": len(needs_review_ids),
            "override_count": sum(1 for n in neurons if n.override_applied),
            "status_counts": dict(status_counts),
            "type_counts": dict(type_counts),
        },
        "hubs": {
            "topics": sorted_topics,
            "sections": sorted_sections,
            "years": sorted_years,
        },
        "chains": {
            "amendments": amendment_chains,
            "supersessions": superseded_chains,
        },
        "health": {
            "orphan_neurons": orphan_ids,
            "needs_review_neurons": needs_review_ids,
            "unenriched_active_neurons": [
                n.id for n in neurons if n.status in {"active", "amended"} and not n.ai_enriched
            ],
        },
        "nodes": nodes_payload,
    }
