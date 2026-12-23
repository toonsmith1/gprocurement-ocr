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
            year_be = extract_year_be(title, doc_date, body)
            edition = extract_edition(title, body)
            neuron_id = make_neuron_id(doc_type, year_be, uuid)
            note_name = _unique_note_name(title, uuid)

            full_text = f"{title}\n{body}"
            sections = extract_sections(full_text)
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
        year_be = extract_year_be(title, doc_date, "")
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
            # Must share at least one legal topic
            if not _shares_topic(src, tgt):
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
            if not _shares_topic(src, tgt):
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
) -> Tuple[List[Neuron], int]:
    """Remove neurons marked `ignore: true` in legal_overrides.yaml and optionally redirect all their links.

    Must run after AI enrichment (so cached links are populated) and before resolve_bidirectional_synapses.
    """
    if overrides_file is None or not overrides_file.exists():
        return neurons, 0
    try:
        raw = yaml.safe_load(overrides_file.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError) as exc:
        logger.warning("Failed reading legal overrides %s: %s", overrides_file, exc)
        return neurons, 0

    overrides_map = raw.get("overrides") if isinstance(raw, dict) else None
    if not isinstance(overrides_map, dict) or not overrides_map:
        return neurons, 0

    by_id: Dict[str, Neuron] = {n.id: n for n in neurons}
    by_uuid: Dict[str, Neuron] = {n.uuid.lower(): n for n in neurons}

    def _resolve_ref(ref: str) -> Optional[Neuron]:
        key = str(ref).strip()
        return by_id.get(key) or by_uuid.get(key.lower())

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

    def _resolve_ref(ref: str) -> Optional[Neuron]:
        key = str(ref).strip()
        return by_id.get(key) or by_uuid.get(key.lower())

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
            if spec.get("status") in {"cancelled", "superseded"} and not neuron.cancelled_reason:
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
    """Flag older active circulars & child amendments affected by newer legal changes.

    Non-destructive: never deletes or cancels old circulars automatically, but attaches
    structured stale_warnings so humans and AI agents verify whether the circular's
    interpretation still holds under the amended/new law.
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
                        }
                    )

        # Case 2: Older circular referencing a core law or clause changed later
        if n.doc_type == "หนังสือเวียน":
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
                    shared_clauses = sorted(n_clauses.intersection(ch.cites_clauses))
                    trigger_reason = ""
                    if direct_link:
                        action = "ถูกยกเลิก/แทนที่" if ch.id in law.superseded_by else "มีการแก้ไขเพิ่มเติม"
                        trigger_reason = f"อ้างอิงกฎหมายแม่บทที่{action}ภายหลัง"
                    elif ch.id in law.superseded_by and shared_topics and shared_sections:
                        trigger_reason = "กฎหมายหลักในหัวข้อ/มาตราเดียวกันถูกยกเลิกแทนที่ภายหลัง"
                    elif shared_clauses and shared_topics:
                        trigger_reason = f"มีการแก้ไขภายหลังในข้อเดียวกัน ({', '.join(shared_clauses[:4])})"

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

    # Sort sections numerically (มาตรา 5 before มาตรา 56)
    def _sec_sort_key(sec_label: str) -> int:
        parts = sec_label.split()
        return int(parts[-1]) if parts and parts[-1].isdigit() else 9999

    sorted_sections = {k: section_hubs[k] for k in sorted(section_hubs.keys(), key=_sec_sort_key)}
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
