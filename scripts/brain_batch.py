#!/usr/bin/env python3
"""Batch helper for agent-driven daily Neuro-Link enrichment (zero external API keys).

Commands:
  next --limit 5 [--out batch.json]
      Selects the next N highest-priority unenriched active documents (Thai before EN,
      core laws before circulars, newest year first) with their smart-filtered catalog
      and legal text excerpts so an agent can analyze them directly.

  apply <enrichments.json> [--model antigravity]
      Validates every topic against CONTROLLED_TOPICS and every relation ID against the
      real catalog, writes into state/brain_enrichment.json, and prints the comma-separated
      list of newly enriched neuron IDs for `build_brain.py --no-ai --digest-ids ...`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.brain.ai_linker import (  # noqa: E402
    EnrichmentCache,
    _build_catalog_text,
    _sanitize_payload,
    _slice_legal_text,
)
from src.brain.graph import load_neurons_from_project  # noqa: E402
from src.brain.models import CONTROLLED_TOPICS, BrainConfig, Neuron  # noqa: E402

DOC_TYPE_PRIORITY = {
    "พ.ร.บ.": 0,
    "ระเบียบ": 1,
    "กฎกระทรวง": 2,
    "ประกาศ": 3,
    "หนังสือเวียน": 4,
    "คู่มือ": 5,
    "เอกสารอื่น": 6,
}


def _default_config(output_dir: Optional[Path] = None) -> BrainConfig:
    return BrainConfig(
        project_root=PROJECT_ROOT,
        output_dir=output_dir if output_dir is not None else (PROJECT_ROOT / "output"),
        state_file=PROJECT_ROOT / "state" / "processed.json",
        vault_dir=PROJECT_ROOT / "vault",
        enrichment_cache_file=PROJECT_ROOT / "state" / "brain_enrichment.json",
    )


def _priority_key(n: Neuron):
    return (
        n.lang != "th",                        # Thai originals first
        DOC_TYPE_PRIORITY.get(n.doc_type, 9),  # Core laws first, then circulars
        -(n.year_be or 0),                     # Newest year first
        n.id,
    )


CASE_LAW_DOC_TYPES = {"บทวิเคราะห์และคู่มือ", "คำวินิจฉัยอุทธรณ์", "ข้อหารือ กวจ."}


def cmd_next(
    limit: int,
    out_path: Optional[Path],
    output_dir: Optional[Path],
    *,
    include_case_law: bool = False,
) -> int:
    cfg = _default_config(output_dir)
    neurons = load_neurons_from_project(cfg)
    cache = EnrichmentCache(cfg.enrichment_cache_file)

    skipped_types = {"บทวิเคราะห์และคู่มือ"} if include_case_law else CASE_LAW_DOC_TYPES
    unenriched = [
        n
        for n in neurons
        if n.status != "cancelled"
        and n.lang == "th"
        and n.doc_type not in skipped_types
        and n.body_markdown.strip()
        and cache.get(n.uuid, n.content_hash) is None
    ]
    unenriched.sort(key=_priority_key)
    selected = unenriched[:limit]

    payload = {
        "total_neurons": len(neurons),
        "unenriched_remaining": len(unenriched),
        "selected_count": len(selected),
        "include_case_law": include_case_law,
        "controlled_topics": list(CONTROLLED_TOPICS),
        "documents": [
            {
                "id": n.id,
                "uuid": n.uuid,
                "content_hash": n.content_hash,
                "title": n.title,
                "doc_type": n.doc_type,
                "category": n.category,
                "lang": n.lang,
                "doc_no": n.doc_no,
                "doc_date": n.doc_date,
                "year_be": n.year_be,
                "edition": n.edition,
                "pages": n.pages,
                "cites_sections": n.cites_sections,
                "cites_clauses": n.cites_clauses,
                "cites_circulars": n.cites_circulars,
                "rule_topics": n.topics,
                "catalog": _build_catalog_text(neurons, target=n, max_entries=60),
                "excerpt": _slice_legal_text(n.body_markdown, max_chars=9000),
            }
            for n in selected
        ],
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Wrote {len(selected)} document(s) (of {len(unenriched)} unenriched) to {out_path}")
        for d in payload["documents"]:
            print(f"  - {d['id']} | {d['doc_type']} | {d['year_be']} | {d['title'][:80]}")
    else:
        print(text)
    return 0


def cmd_apply(in_path: Path, model_name: str, output_dir: Optional[Path]) -> int:
    cfg = _default_config(output_dir)
    neurons = load_neurons_from_project(cfg)
    by_id = {n.id: n for n in neurons}
    valid_ids = set(by_id.keys())
    cache = EnrichmentCache(cfg.enrichment_cache_file)

    raw = json.loads(in_path.read_text(encoding="utf-8"))
    entries = raw.get("enrichments", raw) if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        raise ValueError("Input JSON must be a list of enrichment objects or {'enrichments': [...]}")

    applied_ids: List[str] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        nid = str(item.get("id") or "").strip()
        neuron = by_id.get(nid)
        if neuron is None:
            print(f"WARNING: Skipping unknown neuron ID: {nid}", file=sys.stderr)
            continue
        sanitized = _sanitize_payload(item, valid_ids=valid_ids, self_id=neuron.id)
        cache.put(neuron.uuid, neuron.content_hash, model_name, sanitized)
        applied_ids.append(neuron.id)

    print(f"APPLIED: {len(applied_ids)} document(s)")
    print("DIGEST_IDS=" + ",".join(applied_ids))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Select next N unenriched docs or apply agent enrichments.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_next = sub.add_parser("next", help="Export next N priority unenriched documents")
    p_next.add_argument("--limit", type=int, default=5)
    p_next.add_argument("--out", type=Path, default=None)
    p_next.add_argument("--output-dir", type=Path, default=None)
    p_next.add_argument(
        "--include-case-law",
        action="store_true",
        help="Include คำวินิจฉัยอุทธรณ์ and ข้อหารือ กวจ. in the queue (skipped by default).",
    )

    p_apply = sub.add_parser("apply", help="Validate & merge enrichment JSON into state/brain_enrichment.json")
    p_apply.add_argument("json_file", type=Path)
    p_apply.add_argument("--model", default="antigravity-direct")
    p_apply.add_argument("--output-dir", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.cmd == "next":
        return cmd_next(args.limit, args.out, args.output_dir, include_case_law=args.include_case_law)
    return cmd_apply(args.json_file, args.model, args.output_dir)


if __name__ == "__main__":
    sys.exit(main())
