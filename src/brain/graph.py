"""Bidirectional synapse graph builder, status propagator, and health auditor."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set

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
)

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_neurons_from_project(config: BrainConfig) -> List[Neuron]:
    """Load all active OCR .md outputs + cancelled stub records from state/processed.json."""
    neurons: List[Neuron] = []
    seen_uuids: Set[str] = set()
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
            # Skip split part files if a primary index file exists? Process full files;
            # split part files have 'part:' in frontmatter
            raw = md_path.read_text(encoding="utf-8")
            meta, body = parse_markdown_frontmatter(raw)
            if "part" in meta and "total_parts" in meta:
                continue

            uuid = str(meta.get("uuid") or "").strip().lower()
            if not uuid:
                uuid = md_path.stem
            if uuid in seen_uuids:
                continue
            seen_uuids.add(uuid)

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

            neurons.append(
                Neuron(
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
            )

    # 2. Load skipped_cancelled entries from state/processed.json as Cancelled Stub Neurons
    if config.state_file.exists():
        try:
            state_data = json.loads(config.state_file.read_text(encoding="utf-8"))
            items = state_data.get("items", {}) if isinstance(state_data, dict) else {}
        except (json.JSONDecodeError, OSError):
            items = {}

        for uuid_key, entry in sorted(items.items()):
            if not isinstance(entry, dict) or entry.get("status") != "skipped_cancelled":
                continue
            uuid = str(entry.get("uuid") or uuid_key).strip().lower()
            if uuid in seen_uuids:
                continue
            seen_uuids.add(uuid)

            title = str(entry.get("title") or uuid).strip()
            category = str(entry.get("category") or "uncategorized").strip()
            doc_no = str(entry.get("doc_no") or "").strip()
            doc_date = str(entry.get("doc_date") or "").strip()
            source_url = str(entry.get("pdf_url") or "").strip()
            source_filename = str(entry.get("filename") or "").strip()
            reason = str(entry.get("reason") or "ยกเลิก").strip()

            doc_type = detect_doc_type(title, category)
            lang = detect_language(title, "")
            year_be = extract_year_be(title, doc_date, "")
            edition = extract_edition(title, "")
            neuron_id = make_neuron_id(doc_type, year_be, uuid)
            note_name = _unique_note_name(title, uuid)
            topics = extract_rule_topics(title, "")

            neurons.append(
                Neuron(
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
            )

    # Sort deterministically: newest doc_date first, then Thai before English, then title
    neurons.sort(
        key=lambda n: (
            n.status in {"cancelled", "superseded"},
            n.lang != "th",
            -(n.year_be or 0),
            n.title,
        )
    )
    return neurons


import re

_FULL_REPEAL_RE = re.compile(
    r"(?:ให้ยกเลิก\s*(?:กฎกระทรวง|ระเบียบ|ประกาศ|หนังสือ)|"
    r"ยกเลิก(?:กฎกระทรวง|ระเบียบ|ประกาศ)[^。\n]{0,80}?ทั้งฉบับ|"
    r"\b(?:is|are)\s+hereby\s+repealed\b)",
    re.IGNORECASE,
)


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
            "year_be": n.year_be,
            "edition": n.edition,
            "pages": n.pages,
            "source_url": n.source_url,
            "summary_1line": n.summary_1line,
            "key_points": n.key_points,
            "practical_notes": n.practical_notes,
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
                {"id": rid, "title": by_id[rid].title}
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
                {"id": aid, "title": by_id[aid].title, "year_be": by_id[aid].year_be}
                for aid in n.amended_by
                if aid in by_id
            ],
        }
        for n in neurons
        if n.amended_by
    ]

    return {
        "version": 1,
        "built_at": _now_iso(),
        "meta": {
            "total_neurons": len(neurons),
            "ai_enriched_count": sum(1 for n in neurons if n.ai_enriched),
            "total_synapses": total_doc_synapses,
            "topic_hubs_count": len(sorted_topics),
            "section_hubs_count": len(sorted_sections),
            "year_hubs_count": len(sorted_years),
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
            "unenriched_active_neurons": [
                n.id for n in neurons if n.status in {"active", "amended"} and not n.ai_enriched
            ],
        },
        "nodes": nodes_payload,
    }
