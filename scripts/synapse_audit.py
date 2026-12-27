#!/usr/bin/env python3
"""Synapse Audit & Safe Link-Merge Helper for the Daily 06:00 AM Special Synapse Team.

Subcommands:
  1. `hunt`: Scans the built Neuro-Link Brain (`vault/99_System/neuro_graph.json`) and raw
     Markdown documents to find active/amended neurons with missed or under-linked synapses
     (isolated docs, low-degree docs, unlinked circular/law mentions, and older enriched docs
     that predate newly added laws such as ป.ป.ช., หลักการจำแนกประเภทรายจ่ายฯ, or ราคากลาง 2569).
     Outputs a compact JSON dossier with pre-scored candidate targets for rapid, zero-hallucination
     verification within a 10-minute daily budget.

  2. `merge`: Safely merges verified new synapses (`related_ids`, `amends_ids`, `supersedes_ids`)
     and optional fresh enrichment fields into `state/brain_enrichment.json` WITHOUT overwriting
     existing summaries/key_points/practical_notes unless explicitly provided.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.brain.ai_linker import EnrichmentCache, _sanitize_payload  # noqa: E402
from src.brain.graph import load_neurons_from_project  # noqa: E402
from src.brain.models import CONTROLLED_TOPICS, BrainConfig, Neuron, thai_to_arabic_digits  # noqa: E402

# High-signal Thai procurement/legal domain terms for semantic candidate matching
_LEGAL_CONCEPT_CUES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("หลักประกัน/e-LG/พันธบัตร", ("หลักประกัน", "ค้ำประกัน", "e-lg", "พันธบัตร", "ริบหลักประกัน")),
    ("ค่าปรับ/งดลดค่าปรับ/เหตุสุดวิสัย", ("ค่าปรับ", "งดหรือลดค่าปรับ", "เหตุสุดวิสัย", "ขยายระยะเวลา")),
    ("บอกเลิกสัญญา/ทิ้งงาน", ("บอกเลิกสัญญา", "เลิกสัญญา", "ผู้ทิ้งงาน", "ทิ้งงาน")),
    ("ราคากลาง/Factor F/ค่า K", ("ราคากลาง", "factor f", "ค่า k", "ปรับราคา", "ถอดแบบ", "boq", "ค่าแรงงาน", "ค่าขนส่ง")),
    ("ตรวจรับ/บริหารสัญญา/จ้างช่วง", ("ตรวจรับพัสดุ", "คณะกรรมการตรวจรับ", "ควบคุมงาน", "จ้างช่วง", "โอนสิทธิเรียกร้อง")),
    ("งบประมาณ/เบิกจ่าย/จำแนกรายจ่าย", ("งบประมาณ", "เบิกเงินจากคลัง", "ก่อหนี้ผูกพัน", "จำแนกประเภทรายจ่าย", "วัสดุ", "ครุภัณฑ์", "สาธารณูปโภค")),
    ("โปร่งใส/ป.ป.ช./ขัดกันแห่งผลประโยชน์", ("ป.ป.ช.", "ทุจริต", "ข้อตกลงคุณธรรม", "เปิดเผยข้อมูล", "open data", "มีส่วนได้เสีย")),
    ("e-GP/e-bidding/e-market/สารบรรณ", ("e-gp", "e-bidding", "e-market", "ลายมือชื่ออิเล็กทรอนิกส์", "สารบรรณ", "ประชุมผ่านสื่ออิเล็กทรอนิกส์")),
    ("ที่ปรึกษา/ออกแบบควบคุมงาน", ("ที่ปรึกษา", "ออกแบบ", "ควบคุมงานก่อสร้าง")),
    ("ผู้ประกอบการงานก่อสร้าง/ขึ้นทะเบียน", ("ผู้ประกอบการงานก่อสร้าง", "ขึ้นทะเบียนผู้ประกอบการ", "ตรวจติดตาม", "หนังสือรับรองผลงาน")),
    ("พัสดุส่งเสริม/SME/MIT/ยาเวชภัณฑ์", ("ส่งเสริมหรือสนับสนุน", "made in thailand", "sme", "บัญชียาหลัก", "เป็นมิตรกับสิ่งแวดล้อม")),
)

_WO_REF_RE = re.compile(r"ว\.?\s*(\d{1,4})\b")


def _default_config(output_dir: Optional[Path] = None) -> BrainConfig:
    return BrainConfig(
        project_root=PROJECT_ROOT,
        output_dir=output_dir if output_dir is not None else (PROJECT_ROOT / "drive_cache"),
        state_file=PROJECT_ROOT / "state" / "processed.json",
        vault_dir=PROJECT_ROOT / "vault",
        enrichment_cache_file=PROJECT_ROOT / "state" / "brain_enrichment.json",
    )


def _direct_links(nd: Dict[str, Any]) -> Set[str]:
    return set(
        (nd.get("amends") or [])
        + (nd.get("amended_by") or [])
        + (nd.get("supersedes") or [])
        + (nd.get("superseded_by") or [])
        + (nd.get("related") or [])
    )


def _extract_concepts(text_lower: str) -> Set[str]:
    found: Set[str] = set()
    for name, cues in _LEGAL_CONCEPT_CUES:
        if any(c in text_lower for c in cues):
            found.add(name)
    return found


def cmd_hunt(
    limit: int,
    max_degree: int,
    output_dir: Optional[Path],
    out_path: Optional[Path],
    include_enriched: bool,
    include_appeals: bool = False,
    include_consultations: bool = False,
) -> int:
    cfg = _default_config(output_dir)
    graph_file = cfg.vault_dir / "99_System" / "neuro_graph.json"
    if not graph_file.exists():
        print(f"ERROR: {graph_file} not found. Run build_brain.py first.", file=sys.stderr)
        return 1

    graph_data = json.loads(graph_file.read_text(encoding="utf-8"))
    gnodes: Dict[str, Dict[str, Any]] = graph_data.get("nodes", {})
    neurons = load_neurons_from_project(cfg)
    raw_by_id: Dict[str, Neuron] = {n.id: n for n in neurons}

    all_active_ids = [
        nid for nid, nd in gnodes.items()
        if nd.get("status") in {"active", "amended"}
    ]
    appeals_active_count = sum(
        1 for nid in all_active_ids if gnodes[nid].get("doc_type") == "คำวินิจฉัยอุทธรณ์"
    )
    consultations_active_count = sum(
        1 for nid in all_active_ids if gnodes[nid].get("doc_type") == "ข้อหารือ กวจ."
    )
    active_ids = [
        nid for nid in all_active_ids
        if (include_appeals or gnodes[nid].get("doc_type") != "คำวินิจฉัยอุทธรณ์")
        and (include_consultations or gnodes[nid].get("doc_type") != "ข้อหารือ กวจ.")
    ]

    # Precompute document frequencies for rare sections/clauses & concept profiles
    sec_df: Counter[str] = Counter()
    cl_df: Counter[str] = Counter()
    concepts_by_id: Dict[str, Set[str]] = {}
    wo_owner: Dict[int, List[str]] = defaultdict(list)

    for nid in active_ids:
        nd = gnodes[nid]
        for s in set(nd.get("cites_sections") or []):
            sec_df[s] += 1
        for c in set(nd.get("cites_clauses") or []):
            cl_df[c] += 1

        raw_n = raw_by_id.get(nid)
        sample_txt = thai_to_arabic_digits(
            f"{nd.get('title', '')}\n{nd.get('summary_1line', '')}\n{((raw_n.body_markdown if raw_n else '') or '')[:3500]}"
        ).lower()
        concepts_by_id[nid] = _extract_concepts(sample_txt)

        doc_no_norm = thai_to_arabic_digits(nd.get("doc_no") or "")
        for m in _WO_REF_RE.finditer(doc_no_norm):
            wo_owner[int(m.group(1))].append(nid)

    rare_secs = {s for s, f in sec_df.items() if 2 <= f <= 12}
    rare_cls = {c for c, f in cl_df.items() if 2 <= f <= 12}

    # Score every active/amended node for missed-synapse audit priority
    deg_by_id = {nid: len(_direct_links(gnodes[nid])) for nid in active_ids}
    isolated_count = sum(1 for nid in active_ids if deg_by_id[nid] == 0)
    low_deg_count = sum(1 for nid in active_ids if 1 <= deg_by_id[nid] <= 2)

    candidates: List[Tuple[Tuple[int, int, int, str], str]] = []
    for nid in active_ids:
        nd = gnodes[nid]
        deg = deg_by_id[nid]
        if deg > max_degree:
            continue
        if not include_enriched and nd.get("ai_enriched") and deg >= 2:
            continue
        # Priority: 0-degree first, then lower degree, then unenriched first, then newer year
        prio = (
            0 if deg == 0 else (1 if deg == 1 else 2),
            deg,
            0 if not nd.get("ai_enriched") else 1,
            -(nd.get("year_be") or 0),
        )
        candidates.append((prio, nid))

    candidates.sort(key=lambda x: (x[0], x[1]))
    selected_ids = [nid for _, nid in candidates[:limit]]

    # Build rich dossier with suggested target candidates for each selected neuron
    dossier_items: List[Dict[str, Any]] = []
    for nid in selected_ids:
        nd = gnodes[nid]
        raw_n = raw_by_id.get(nid)
        existing_links = _direct_links(nd)
        body = (raw_n.body_markdown if raw_n else "") or ""
        norm_body = thai_to_arabic_digits(f"{nd.get('title', '')}\n{body[:6000]}")

        # Find unlinked ว XXX mentions in body
        unlinked_wo_hits: Set[str] = set()
        for m in _WO_REF_RE.finditer(norm_body):
            for tid in wo_owner.get(int(m.group(1)), ()):
                if tid != nid and tid not in existing_links:
                    unlinked_wo_hits.add(tid)

        my_secs = set(nd.get("cites_sections") or [])
        my_cls = set(nd.get("cites_clauses") or [])
        my_topics = set(nd.get("topics") or [])
        my_concepts = concepts_by_id.get(nid, set())

        scored_targets: List[Tuple[int, List[str], str]] = []
        for tid in active_ids:
            if tid == nid or tid in existing_links:
                continue
            tnd = gnodes[tid]
            score = 0
            reasons: List[str] = []

            if tid in unlinked_wo_hits:
                score += 12
                reasons.append("unlinked_wo_mention")

            shared_rsec = my_secs.intersection(tnd.get("cites_sections") or []).intersection(rare_secs)
            if shared_rsec:
                score += len(shared_rsec) * 4
                reasons.append(f"shared_sections:{sorted(shared_rsec)[:3]}")

            shared_rcl = my_cls.intersection(tnd.get("cites_clauses") or []).intersection(rare_cls)
            if shared_rcl:
                score += len(shared_rcl) * 3
                reasons.append(f"shared_clauses:{sorted(shared_rcl)[:3]}")

            shared_con = my_concepts.intersection(concepts_by_id.get(tid, set()))
            if shared_con:
                score += len(shared_con) * 3
                reasons.append(f"concepts:{sorted(shared_con)[:2]}")

            shared_top = my_topics.intersection(tnd.get("topics") or [])
            if shared_top:
                score += len(shared_top) * 2

            # Slight boost for core statutory / related law / guide anchors
            if tnd.get("doc_type") in {"พ.ร.บ.", "ระเบียบ", "กฎกระทรวง", "กฎหมายที่เกี่ยวข้อง", "บทวิเคราะห์และคู่มือ", "คู่มือ"}:
                if score > 0:
                    score += 2

            if score >= 5:
                scored_targets.append((score, reasons, tid))

        scored_targets.sort(key=lambda x: (-x[0], x[2]))
        suggested = [
            {
                "id": tid,
                "doc_type": gnodes[tid].get("doc_type"),
                "year_be": gnodes[tid].get("year_be"),
                "doc_no": gnodes[tid].get("doc_no"),
                "title": gnodes[tid].get("title"),
                "summary_1line": gnodes[tid].get("summary_1line", ""),
                "score": sc,
                "reasons": rs,
            }
            for sc, rs, tid in scored_targets[:10]
        ]

        dossier_items.append(
            {
                "id": nid,
                "title": nd.get("title"),
                "category": nd.get("category"),
                "doc_type": nd.get("doc_type"),
                "doc_no": nd.get("doc_no"),
                "doc_date": nd.get("doc_date"),
                "year_be": nd.get("year_be"),
                "status": nd.get("status"),
                "ai_enriched": bool(nd.get("ai_enriched")),
                "current_direct_degree": deg_by_id[nid],
                "current_links": sorted(existing_links),
                "topics": nd.get("topics") or [],
                "cites_sections": nd.get("cites_sections") or [],
                "cites_clauses": nd.get("cites_clauses") or [],
                "concepts": sorted(my_concepts),
                "body_excerpt": body[:2400],
                "suggested_targets": suggested,
            }
        )

    payload = {
        "stats": {
            "total_neurons": len(gnodes),
            "active_and_amended": len(active_ids),
            "appeals_case_law_count": appeals_active_count,
            "consultations_count": consultations_active_count,
            "total_synapses": (graph_data.get("meta") or {}).get("total_synapses", 0),
            "isolated_active_count": isolated_count,
            "low_degree_active_count": low_deg_count,
            "selected_count": len(dossier_items),
        },
        "controlled_topics": list(CONTROLLED_TOPICS),
        "candidates": dossier_items,
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(
            f"HUNT_COMPLETE: selected={len(dossier_items)} | isolated={isolated_count} | low_deg={low_deg_count} | "
            f"appeals_skipped={appeals_active_count if not include_appeals else 0} | "
            f"consultations_skipped={consultations_active_count if not include_consultations else 0} -> {out_path}"
        )
    else:
        print(text)
    return 0


def cmd_merge(in_path: Path, model_name: str, output_dir: Optional[Path]) -> int:
    """Safely merge verified new synapses (and optional enrichments) into state/brain_enrichment.json."""
    cfg = _default_config(output_dir)
    neurons = load_neurons_from_project(cfg)
    by_id = {n.id: n for n in neurons}
    valid_ids = set(by_id.keys())
    cache = EnrichmentCache(cfg.enrichment_cache_file)

    raw = json.loads(in_path.read_text(encoding="utf-8"))
    entries = raw.get("updates", raw.get("enrichments", raw)) if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        raise ValueError("Input JSON must be a list or {'updates': [...]}")

    merged_ids: List[str] = []
    added_links_total = 0

    for item in entries:
        if not isinstance(item, dict):
            continue
        nid = str(item.get("id") or "").strip()
        neuron = by_id.get(nid)
        if neuron is None:
            print(f"WARNING: Skipping unknown neuron ID: {nid}", file=sys.stderr)
            continue

        existing = cache.get(neuron.uuid, neuron.content_hash) or {}
        # Preserve existing textual enrichment fields unless explicitly provided in item
        combined: Dict[str, Any] = {
            "summary_1line": item.get("summary_1line") or existing.get("summary_1line", ""),
            "key_points": item.get("key_points") if item.get("key_points") else existing.get("key_points", []),
            "practical_notes": item.get("practical_notes") if item.get("practical_notes") else existing.get("practical_notes", []),
            "topics": item.get("topics") if item.get("topics") else existing.get("topics", list(neuron.topics)),
            "effective_date": item.get("effective_date") or existing.get("effective_date", ""),
            "amendment_details": item.get("amendment_details") if item.get("amendment_details") else existing.get("amendment_details", []),
        }

        for field in ("amends_ids", "supersedes_ids", "related_ids"):
            prev = list(existing.get(field) or [])
            incoming = list(item.get(field) or [])
            merged_list = list(dict.fromkeys([*prev, *incoming]))
            added_links_total += max(0, len(merged_list) - len(prev))
            combined[field] = merged_list

        sanitized = _sanitize_payload(combined, valid_ids=valid_ids, self_id=neuron.id)
        cache.put(neuron.uuid, neuron.content_hash, model_name, sanitized)
        merged_ids.append(neuron.id)

    print(f"MERGED: {len(merged_ids)} document(s), +{added_links_total} new explicit link(s)")
    print("HUNT_IDS=" + ",".join(merged_ids))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit and merge missed synapses for the Weekly 06:00 AM Special Synapse Team.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_hunt = sub.add_parser("hunt", help="Find highest-priority under-linked neurons & suggested synapse targets")
    p_hunt.add_argument("--limit", type=int, default=6, help="Max candidates to export per run")
    p_hunt.add_argument("--max-degree", type=int, default=3, help="Include active docs with direct links <= max-degree")
    p_hunt.add_argument("--include-enriched", action="store_true", help="Also audit already-enriched low-degree docs")
    p_hunt.add_argument("--include-appeals", action="store_true", help="Also include individual คำวินิจฉัยอุทธรณ์ case-law nodes")
    p_hunt.add_argument("--include-consultations", action="store_true", help="Also include individual ข้อหารือ กวจ. consultation nodes")
    p_hunt.add_argument("--output-dir", type=Path, default=None)
    p_hunt.add_argument("--out", type=Path, default=None)

    p_merge = sub.add_parser("merge", help="Safely merge verified new synapses into state/brain_enrichment.json")
    p_merge.add_argument("input_json", type=Path)
    p_merge.add_argument("--model", type=str, default="antigravity-synapse-squad")
    p_merge.add_argument("--output-dir", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.cmd == "hunt":
        return cmd_hunt(
            limit=args.limit,
            max_degree=args.max_degree,
            output_dir=args.output_dir,
            out_path=args.out,
            include_enriched=args.include_enriched,
            include_appeals=args.include_appeals,
            include_consultations=args.include_consultations,
        )
    if args.cmd == "merge":
        return cmd_merge(args.input_json, model_name=args.model, output_dir=args.output_dir)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
