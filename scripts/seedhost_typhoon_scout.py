#!/usr/bin/env python3
"""Seedhost + Typhoon Preliminary Legal Scout Worker (0% Antigravity quota).

Runs on Seedhost using Seedhost's TYPHOON_API_KEY (default: typhoon-v2.5-30b-a3b-instruct)
to pre-screen the next N highest-priority unenriched active Thai core documents and draft:
  - draft_summary_1line, draft_key_points, draft_topics
  - candidate_amends_ids, candidate_supersedes_ids, candidate_related_ids
  - staleness_flag, scout_note

Writes strictly to `output/_triage/typhoon_prescout.json` and
`output/_triage/TYPHOON_PRESCOUT_REPORT.md` so Antigravity reads pre-screened drafts
from Google Drive (`drive_cache/_triage/`) and performs final legal verification WITHOUT
ever risking git conflicts on `state/brain_enrichment.json`.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.brain_batch import CASE_LAW_DOC_TYPES, _priority_key  # noqa: E402
from src.brain.ai_linker import (  # noqa: E402
    EnrichmentCache,
    _build_catalog_text,
    _slice_legal_text,
    resolve_llm_settings,
)
from src.brain.graph import load_neurons_from_project  # noqa: E402
from src.brain.models import (  # noqa: E402
    CONTROLLED_TOPIC_SET,
    BrainConfig,
    Neuron,
    write_text_atomic,
)

SCOUT_SYSTEM_PROMPT = """คุณคือผู้ช่วยสืบค้นและคัดกรองกฎหมายเบื้องต้น (Preliminary Scout) บน Seedhost เพื่อส่งร่างให้หัวหน้าทีมกฎหมาย (Antigravity) ตรวจรับรองขั้นสุดท้าย
ตอบกลับเป็น JSON object เดียวเท่านั้น (ห้ามใส่ข้อความอื่นนอก JSON)

กฎเคร่งครัด:
1. เลือก draft_topics เฉพาะจากรายการ CONTROLLED_TOPICS ที่ให้เท่านั้น (1-4 หัวข้อ)
2. เลือก ID ใน candidate_amends_ids, candidate_supersedes_ids, candidate_related_ids เฉพาะจาก CATALOG ที่ให้เท่านั้น ห้ามแต่ง ID เอง และห้ามใส่ ID ของตัวเอง
3. draft_summary_1line เป็นภาษาไทยกระชับไม่เกิน 180 ตัวอักษร
4. staleness_flag เลือกได้เฉพาะ: "none" | "needs_review" | "repealed_basis"
5. scout_note ระบุสั้นๆ ว่าประเด็นใดที่หัวหน้าทีมกฎหมายควรตรวจสอบเป็นพิเศษ (เช่น มีการแก้ไขข้อเดิม ยกเลิก ว เดิม หรืออ้างอิง พ.ร.บ.อื่น)

รูปแบบ JSON:
{
  "draft_summary_1line": "...",
  "draft_key_points": ["...", "..."],
  "draft_topics": ["..."],
  "candidate_amends_ids": [],
  "candidate_supersedes_ids": [],
  "candidate_related_ids": [],
  "staleness_flag": "none",
  "scout_note": "..."
}"""

VALID_STALENESS = {"none", "needs_review", "repealed_basis"}


def _now_bkk_iso() -> str:
    bkk = timezone(timedelta(hours=7))
    return datetime.now(bkk).isoformat(timespec="seconds")


def _load_scout_cache(path: Path) -> Dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"version": 1, "updated_at": _now_bkk_iso(), "entries": {}}


def _save_scout_cache(path: Path, cache: Dict[str, Any]) -> None:
    cache["updated_at"] = _now_bkk_iso()
    write_text_atomic(path, json.dumps(cache, ensure_ascii=False, indent=2) + "\n")


def _extract_json_obj(raw_text: str) -> Dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", text)
        if not m:
            raise
        parsed = json.loads(m.group(0))
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object from Typhoon scout response")
    return parsed


def _sanitize_id_list(raw: Any, valid_ids: Set[str], self_id: str) -> List[str]:
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for x in raw:
        sid = str(x or "").strip()
        if sid and sid != self_id and sid in valid_ids and sid not in out:
            out.append(sid)
    return out[:12]


def _sanitize_scout_payload(raw: Dict[str, Any], valid_ids: Set[str], neuron: Neuron) -> Dict[str, Any]:
    raw_topics = raw.get("draft_topics") if isinstance(raw.get("draft_topics"), list) else []
    topics = [str(t).strip() for t in raw_topics if str(t).strip() in CONTROLLED_TOPIC_SET][:4]
    if not topics:
        topics = [t for t in neuron.topics if t in CONTROLLED_TOPIC_SET][:3]

    raw_kps = raw.get("draft_key_points") if isinstance(raw.get("draft_key_points"), list) else []
    key_points = [str(k).strip()[:260] for k in raw_kps if str(k).strip()][:5]

    flag = str(raw.get("staleness_flag") or "none").strip().lower()
    if flag not in VALID_STALENESS:
        flag = "none"

    return {
        "draft_summary_1line": str(raw.get("draft_summary_1line") or "").strip()[:180],
        "draft_key_points": key_points,
        "draft_topics": topics,
        "candidate_amends_ids": _sanitize_id_list(raw.get("candidate_amends_ids"), valid_ids, neuron.id),
        "candidate_supersedes_ids": _sanitize_id_list(raw.get("candidate_supersedes_ids"), valid_ids, neuron.id),
        "candidate_related_ids": _sanitize_id_list(raw.get("candidate_related_ids"), valid_ids, neuron.id),
        "staleness_flag": flag,
        "scout_note": str(raw.get("scout_note") or "").strip()[:280],
    }


def _call_typhoon_scout(
    client: Any,
    model: str,
    neuron: Neuron,
    neurons: List[Neuron],
    valid_ids: Set[str],
    *,
    max_retries: int = 3,
) -> Dict[str, Any]:
    catalog = _build_catalog_text(neurons, target=neuron, max_entries=65)
    excerpt = _slice_legal_text(neuron.body_markdown, max_chars=9500)
    user_msg = (
        f"เอกสารเป้าหมาย:\n"
        f"- ID: {neuron.id}\n"
        f"- ประเภท: {neuron.doc_type}\n"
        f"- ชื่อเรื่อง: {neuron.title}\n"
        f"- เลขที่/วันที่: {neuron.doc_no} | {neuron.doc_date}\n"
        f"- อ้างอิงเบื้องต้น: มาตรา={neuron.cites_sections[:12]} | ข้อ={neuron.cites_clauses[:12]} | ว={neuron.cites_circulars[:12]}\n\n"
        f"CONTROLLED_TOPICS:\n{json.dumps(sorted(CONTROLLED_TOPIC_SET), ensure_ascii=False)}\n\n"
        f"CATALOG:\n{catalog}\n\n"
        f"เนื้อหาเอกสาร (ตัดตอน):\n{excerpt}"
    )

    last_exc: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SCOUT_SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.0,
                max_tokens=1500,
            )
            content = resp.choices[0].message.content or ""
            obj = _extract_json_obj(content)
            return _sanitize_scout_payload(obj, valid_ids, neuron)
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                wait = min(30.0, (2.0 ** attempt) + 1.0)
                print(
                    f"[WARN] Typhoon scout failed for {neuron.id} (attempt {attempt}/{max_retries}): {exc}; retrying in {wait:.1f}s",
                    file=sys.stderr,
                )
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"Typhoon scout failed for {neuron.id}: {last_exc}")


def _rules_only_draft(neuron: Neuron) -> Dict[str, Any]:
    flag = "needs_review" if neuron.stale_warnings else "none"
    return {
        "draft_summary_1line": neuron.title[:180],
        "draft_key_points": [],
        "draft_topics": [t for t in neuron.topics if t in CONTROLLED_TOPIC_SET][:4],
        "candidate_amends_ids": [],
        "candidate_supersedes_ids": [],
        "candidate_related_ids": [],
        "staleness_flag": flag,
        "scout_note": "rules-only shortlist (awaiting Typhoon draft on Seedhost)",
    }


def _escape_md(text: str) -> str:
    return (text or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _write_scout_report(report_path: Path, cache: Dict[str, Any], unenriched_total: int) -> None:
    entries = list((cache.get("entries") or {}).values())
    entries.sort(key=lambda r: (str(r.get("year_be") or ""), str(r.get("id") or "")), reverse=True)

    lines: List[str] = [
        "# รายงานร่างคัดกรองเบื้องต้นโดย Seedhost + Typhoon (TYPHOON_PRESCOUT_REPORT)",
        "",
        f"- อัปเดตล่าสุด: `{cache.get('updated_at', _now_bkk_iso())}`",
        f"- ร่างคัดกรองที่แคชไว้ทั้งหมด: **{len(entries)}** ฉบับ (คิวกฎหมายหลักที่ยังไม่ enrich: **{unenriched_total}** ฉบับ)",
        "- หมายเหตุ: ไฟล์นี้เป็น **ร่างเบื้องต้นจาก Seedhost + Typhoon** เพื่อให้ Antigravity ตรวจสอบทางกฎหมายขั้นสุดท้ายก่อนบันทึกเข้า `state/brain_enrichment.json`",
        "",
        "| ID | ประเภท | ปี | ธง | ร่างสรุป 1 บรรทัด | ผู้สมัครสายประสาท | หมายเหตุ |",
        "|---|---|---:|---|---|---|---|",
    ]
    for e in entries:
        cands = (
            len(e.get("candidate_amends_ids") or [])
            + len(e.get("candidate_supersedes_ids") or [])
            + len(e.get("candidate_related_ids") or [])
        )
        lines.append(
            f"| `{e.get('id')}` | {_escape_md(str(e.get('doc_type') or ''))} | {e.get('year_be') or '-'} "
            f"| `{e.get('staleness_flag') or 'none'}` | {_escape_md(str(e.get('draft_summary_1line') or e.get('title') or ''))} "
            f"| {cands} ลิงก์ | {_escape_md(str(e.get('scout_note') or ''))} |"
        )
    lines.append("")
    write_text_atomic(report_path, "\n".join(lines))


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="seedhost_typhoon_scout.py",
        description="Preliminary legal scouting worker on Seedhost using Typhoon 2.5 (writes to output/_triage/).",
    )
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "drive_cache")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "output" / "_triage")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--delay", type=float, default=1.5)
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="HTTP timeout in seconds per Typhoon API request.",
    )
    parser.add_argument("--provider", choices=["typhoon", "openrouter", "gemini"], default=None)
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--env", type=Path, default=None)
    parser.add_argument("--rules-only", action="store_true", help="Skip LLM API calls and emit deterministic shortlist.")
    parser.add_argument("--force", action="store_true", help="Re-scout even already-cached unchanged documents.")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    for noisy in ("urllib3", "httpx", "httpcore", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    args = parse_args(argv)
    if args.limit < 1:
        print("ERROR: --limit must be >= 1", file=sys.stderr, flush=True)
        return 2

    env_path = args.env if args.env is not None else (PROJECT_ROOT / ".env")
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)

    cfg = BrainConfig(
        project_root=PROJECT_ROOT,
        output_dir=args.output_dir,
        state_file=PROJECT_ROOT / "state" / "processed.json",
        vault_dir=PROJECT_ROOT / "vault",
        enrichment_cache_file=PROJECT_ROOT / "state" / "brain_enrichment.json",
    )
    neurons = load_neurons_from_project(cfg)
    valid_ids = {n.id for n in neurons}
    enrich_cache = EnrichmentCache(cfg.enrichment_cache_file)

    unenriched = [
        n
        for n in neurons
        if n.status != "cancelled"
        and n.lang == "th"
        and n.doc_type not in CASE_LAW_DOC_TYPES
        and n.body_markdown.strip()
        and enrich_cache.get(n.uuid, n.content_hash) is None
    ]
    unenriched.sort(key=_priority_key)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.out_dir / "typhoon_prescout.json"
    report_path = args.out_dir / "TYPHOON_PRESCOUT_REPORT.md"
    scout_cache = _load_scout_cache(json_path)
    entries: Dict[str, Dict[str, Any]] = scout_cache.setdefault("entries", {})

    # Pick up to --limit unenriched docs not yet scouted (unless --force)
    candidates: List[Neuron] = []
    for n in unenriched:
        prev = entries.get(n.uuid)
        if not args.force and isinstance(prev, dict) and prev.get("content_hash") == n.content_hash:
            if args.rules_only or prev.get("source") != "rules-only":
                continue
        candidates.append(n)
        if len(candidates) >= args.limit:
            break

    print(
        f"[SCOUT] neurons={len(neurons)} | unenriched_core={len(unenriched)} | "
        f"cached_drafts={len(entries)} | selected={len(candidates)}",
        flush=True,
    )

    failed_count = 0
    if args.rules_only:
        for n in candidates:
            entries[n.uuid] = {
                "id": n.id,
                "uuid": n.uuid,
                "content_hash": n.content_hash,
                "title": n.title,
                "doc_type": n.doc_type,
                "year_be": n.year_be,
                "doc_no": n.doc_no,
                "doc_date": n.doc_date,
                "cites_sections": n.cites_sections,
                "cites_clauses": n.cites_clauses,
                "cites_circulars": n.cites_circulars,
                "source": "rules-only",
                "scouted_at": _now_bkk_iso(),
                **_rules_only_draft(n),
            }
        _save_scout_cache(json_path, scout_cache)
    elif candidates:
        prov, api_key, base_url, model = resolve_llm_settings(provider=args.provider, model_override=args.model)
        if not api_key or api_key == "your_typhoon_api_key_here":
            print(
                f"ERROR: Missing valid API key for provider '{prov}'. Set TYPHOON_API_KEY in .env or pass --rules-only.",
                file=sys.stderr,
                flush=True,
            )
            return 2

        from openai import OpenAI  # lazy import so --rules-only stays instant

        client = OpenAI(api_key=api_key, base_url=base_url, timeout=args.timeout, max_retries=0)
        for idx, n in enumerate(candidates):
            if idx > 0 and args.delay > 0:
                time.sleep(args.delay)
            print(f"[SCOUT] ({idx + 1}/{len(candidates)}) {n.id} via {prov}/{model} ...", flush=True)
            try:
                draft = _call_typhoon_scout(client, model, n, neurons, valid_ids)
            except Exception as exc:
                failed_count += 1
                print(
                    f"[WARN] Skipping {n.id} after retries ({exc}); will retry on next run.",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            entries[n.uuid] = {
                "id": n.id,
                "uuid": n.uuid,
                "content_hash": n.content_hash,
                "title": n.title,
                "doc_type": n.doc_type,
                "year_be": n.year_be,
                "doc_no": n.doc_no,
                "doc_date": n.doc_date,
                "cites_sections": n.cites_sections,
                "cites_clauses": n.cites_clauses,
                "cites_circulars": n.cites_circulars,
                "source": f"{prov}:{model}",
                "scouted_at": _now_bkk_iso(),
                **draft,
            }
            _save_scout_cache(json_path, scout_cache)

    _save_scout_cache(json_path, scout_cache)
    _write_scout_report(report_path, scout_cache, len(unenriched))
    failed_suffix = f" | failed={failed_count}" if failed_count > 0 else ""
    print(f"[DONE] Wrote {json_path} & {report_path} (total cached drafts: {len(entries)}){failed_suffix}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
