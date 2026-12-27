#!/usr/bin/env python3
"""Seedhost Typhoon Consultation Triage Worker (ข้อหารือ กวจ. pre-OCR classifier).

Crawls `urls_consultations.txt` (NO PDF downloads, NO year cutoff by default) and uses
Seedhost's TYPHOON_API_KEY (typhoon-v2.5-30b-a3b-instruct by default) to classify every
consultation ruling title into:
  - KEEP_CORE    : Foundational interpretation of พ.ร.บ. 2560 / ระเบียบฯ 2560 (EVEN from 2560-2566!
                   e.g., การสืบราคาวิธีเฉพาะเจาะจง, ความหมายคำว่า "ไม่ได้ผลดี", ตรวจรับ, ค่าปรับ,
                   บอกเลิกสัญญา, จ้างช่วง, โอนสิทธิเรียกร้อง, TOR/ล็อกสเปค, คุณสมบัติ, หลักประกัน)
  - KEEP_CHECK   : Specific factual / ambiguous cases worth checking later if needed
  - SKIP_EXPIRED : Repealed ระเบียบฯ 2535, expired COVID-19 temporary relief, or expired one-off FY waivers

Saves incremental cache atomically after every batch to `state/consult_triage.json` and writes
`output/CONSULT_TRIAGE_REPORT.md` so `run.py --triage-file state/consult_triage.json` prioritizes
KEEP_CORE first without wasting Typhoon OCR credits on expired rulings.
"""

from __future__ import annotations

import argparse
import json
import os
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

from src.brain.ai_linker import resolve_llm_settings  # noqa: E402
from src.brain.models import write_text_atomic  # noqa: E402
from src.config import load_config  # noqa: E402
from src.crawler import DocumentItem, GProcurementCrawler  # noqa: E402
from src.urls_loader import load_urls  # noqa: E402

VALID_TIERS = {"KEEP_CORE", "KEEP_CHECK", "SKIP_EXPIRED"}

TRIAGE_SYSTEM_PROMPT = """คุณคือผู้เชี่ยวชาญกฎหมายจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐของไทย (พ.ร.บ. 2560 และระเบียบกระทรวงการคลังฯ 2560)
หน้าที่ของคุณคือคัดกรอง "ชื่อเรื่องข้อหารือ กวจ." แต่ละรายการเพื่อจัดลำดับความสำคัญก่อนนำไปทำ OCR

กฎสำคัญที่สุด:
1. ห้ามตัดข้อหารือทิ้งเพียงเพราะเป็นปีเก่า (พ.ศ. 2560-2566) เพราะหลักการสำคัญจำนวนมากวางแนวไว้ในยุคต้น!
   - ตัวอย่างที่ต้องจัดเป็น KEEP_CORE เสมอแม้ปี 2560-2566: การสืบราคาโดยวิธีเฉพาะเจาะจง, ความหมายของคำว่า "ไม่ได้ผลดี", มาตรา 56, การตรวจรับพัสดุ, ค่าปรับ/งดลดค่าปรับ, บอกเลิกสัญญา, การจ้างช่วง, การโอนสิทธิเรียกร้อง, TOR/ล็อกสเปค/คุณลักษณะเฉพาะ, คุณสมบัติผู้ยื่นข้อเสนอ, คณะกรรมการซื้อหรือจ้าง/ข้อห้าม, หลักประกันสัญญา, ราคากลาง, การแก้ไขสัญญา, การทิ้งงาน, การจำหน่ายพัสดุ
2. จัดเป็น 3 ระดับเท่านั้น:
   - "KEEP_CORE": ข้อหารือที่วางหลักกฎหมาย/นิยาม/แนวปฏิบัติทั่วไปที่ยังใช้ประโยชน์ได้ใน พ.ร.บ. 2560 หรือระเบียบฯ 2560
   - "KEEP_CHECK": ข้อหารือเฉพาะข้อเท็จจริงแคบๆ หรือยังไม่แน่ชัดจากชื่อเรื่อง ต้องเปิดอ่านตัวเต็มทีหลัง
   - "SKIP_EXPIRED": ข้อหารือที่ใช้ระเบียบสำนักนายกรัฐมนตรีฯ พ.ศ. 2535 (ยกเลิกแล้ว), มาตรการช่วยโควิด-19 ชั่วคราว (ค่าปรับร้อยละ 0 / ขยายเวลาโควิด), หรือข้อยกเว้นเฉพาะกิจของปีงบประมาณเก่าที่สิ้นสุดไปแล้ว
3. ตอบกลับเป็น JSON array เท่านั้น (ห้ามใส่คำอธิบายอื่นนอก JSON):
[
  {"uuid": "<uuid เดิมเป๊ะ>", "tier": "KEEP_CORE|KEEP_CHECK|SKIP_EXPIRED", "reason": "เหตุผลสั้นไม่เกิน 80 ตัวอักษร", "keywords": ["คำสำคัญ1", "คำสำคัญ2"]}
]"""


def _now_bkk_iso() -> str:
    bkk = timezone(timedelta(hours=7))
    return datetime.now(bkk).isoformat(timespec="seconds")


def _load_cache(path: Path) -> Dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"version": 1, "updated_at": _now_bkk_iso(), "items": {}}


def _save_cache(path: Path, cache: Dict[str, Any]) -> None:
    cache["updated_at"] = _now_bkk_iso()
    write_text_atomic(path, json.dumps(cache, ensure_ascii=False, indent=2) + "\n")


def _extract_json_array(raw_text: str) -> List[Dict[str, Any]]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\[[\s\S]*\]", text)
        if not m:
            raise
        parsed = json.loads(m.group(0))
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        return parsed["items"]
    if isinstance(parsed, dict) and isinstance(parsed.get("results"), list):
        return parsed["results"]
    if not isinstance(parsed, list):
        raise ValueError("Expected JSON array from Typhoon triage response")
    return parsed


def _build_batch_prompt(batch: Sequence[DocumentItem]) -> str:
    rows = [
        {
            "uuid": it.uuid,
            "doc_date": it.doc_date,
            "doc_no": it.doc_no,
            "title": it.title,
        }
        for it in batch
    ]
    return (
        "จัดหมวดข้อหารือ กวจ. ชุดนี้ตามกฎ (คืน JSON array ครบทุก uuid):\n"
        + json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    )


def _call_typhoon_batch(
    client: Any,
    model: str,
    batch: Sequence[DocumentItem],
    *,
    max_retries: int = 3,
) -> Dict[str, Dict[str, Any]]:
    prompt = _build_batch_prompt(batch)
    last_exc: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": TRIAGE_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.0,
                max_tokens=2500,
            )
            content = resp.choices[0].message.content or ""
            arr = _extract_json_array(content)
            out: Dict[str, Dict[str, Any]] = {}
            for rec in arr:
                if not isinstance(rec, dict):
                    continue
                uid = str(rec.get("uuid") or "").strip().lower()
                if not uid:
                    continue
                tier = str(rec.get("tier") or "KEEP_CHECK").strip().upper()
                if tier not in VALID_TIERS:
                    tier = "KEEP_CHECK"
                kws = rec.get("keywords")
                if not isinstance(kws, list):
                    kws = []
                out[uid] = {
                    "tier": tier,
                    "reason": str(rec.get("reason") or "").strip()[:240],
                    "keywords": [str(k).strip() for k in kws if str(k).strip()][:6],
                }
            return out
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                wait = min(30.0, (2.0 ** attempt) + 1.0)
                print(
                    f"[WARN] Typhoon batch failed (attempt {attempt}/{max_retries}): {exc}; retrying in {wait:.1f}s",
                    file=sys.stderr,
                )
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"Typhoon triage failed: {last_exc}")


def _triage_chunk_with_split(
    client: Any,
    model: str,
    chunk: Sequence[DocumentItem],
    *,
    max_retries: int = 3,
    min_split_size: int = 5,
) -> Tuple[Dict[str, Dict[str, Any]], Set[str]]:
    """Call Typhoon on a batch, recursively splitting in half on failure and returning failed UUIDs."""
    try:
        return _call_typhoon_batch(client, model, chunk, max_retries=max_retries), set()
    except Exception as exc:
        if len(chunk) > min_split_size:
            mid = len(chunk) // 2
            print(
                f"[WARN] Batch of {len(chunk)} failed ({exc}); splitting into {mid} + {len(chunk) - mid} items ...",
                file=sys.stderr,
            )
            left_map, left_failed = _triage_chunk_with_split(
                client,
                model,
                chunk[:mid],
                max_retries=max_retries,
                min_split_size=min_split_size,
            )
            right_map, right_failed = _triage_chunk_with_split(
                client,
                model,
                chunk[mid:],
                max_retries=max_retries,
                min_split_size=min_split_size,
            )
            return {**left_map, **right_map}, left_failed | right_failed
        print(
            f"[WARN] Skipping {len(chunk)} item(s) after retries ({exc}); will retry automatically on next run.",
            file=sys.stderr,
        )
        return {}, {it.uuid.lower() for it in chunk}


def _escape_md(text: str) -> str:
    return (text or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _write_report(report_path: Path, cache: Dict[str, Any], source_urls: Sequence[str]) -> None:
    items_map: Dict[str, Dict[str, Any]] = cache.get("items", {})
    rows = list(items_map.values())
    rows.sort(key=lambda r: (str(r.get("doc_date") or ""), str(r.get("uuid") or "")), reverse=True)

    counts = {tier: 0 for tier in ("KEEP_CORE", "KEEP_CHECK", "SKIP_EXPIRED")}
    for r in rows:
        t = str(r.get("tier") or "KEEP_CHECK").upper()
        counts[t] = counts.get(t, 0) + 1

    lines: List[str] = [
        "# รายงานคัดกรองข้อหารือ กวจ. ก่อนทำ OCR (CONSULT_TRIAGE_REPORT)",
        "",
        f"- อัปเดตล่าสุด: `{cache.get('updated_at', _now_bkk_iso())}`",
        f"- แหล่งข้อมูล: {', '.join(f'`{u}`' for u in source_urls)}",
        f"- รวมทั้งหมด: **{len(rows)}** รายการ",
        f"  - 🟢 **KEEP_CORE** (หลักการสำคัญ — OCR ก่อน): **{counts['KEEP_CORE']}**",
        f"  - 🟡 **KEEP_CHECK** (เฉพาะข้อเท็จจริง/รอตรวจ): **{counts['KEEP_CHECK']}**",
        f"  - 🔴 **SKIP_EXPIRED** (2535 / โควิด / ยกเลิก / เฉพาะปีเก่า): **{counts['SKIP_EXPIRED']}**",
        "",
        "> หมายเหตุ: ระบบนี้ไม่ตัดข้อหารือตามปี พ.ศ. ทิ้งโดยอัตโนมัติ เพื่อรักษาแนววินิจฉัยหลักการยุคต้น (พ.ศ. 2560-2566)",
        "",
    ]

    tier_meta: Tuple[Tuple[str, str], ...] = (
        ("KEEP_CORE", "## 🟢 KEEP_CORE — ควรทำ OCR ก่อน"),
        ("KEEP_CHECK", "## 🟡 KEEP_CHECK — เฉพาะข้อเท็จจริง / รอตรวจทาน"),
        ("SKIP_EXPIRED", "## 🔴 SKIP_EXPIRED — ยกเลิก / 2535 / โควิด / สิ้นผลแล้ว"),
    )
    for tier, heading in tier_meta:
        subset = [r for r in rows if str(r.get("tier") or "").upper() == tier]
        lines.extend([heading + f" ({len(subset)} รายการ)", ""])
        if not subset:
            lines.extend(["_ไม่มีรายการในกลุ่มนี้_", ""])
            continue
        lines.extend(
            [
                "| วันที่ | เลขที่หนังสือ | ชื่อเรื่อง | เหตุผล / คำสำคัญ | ที่มา | UUID |",
                "|---|---|---|---|---|---|",
            ]
        )
        for r in subset:
            kws = ", ".join(r.get("keywords") or [])
            reason = _escape_md(str(r.get("reason") or ""))
            if kws:
                reason = f"{reason} (`{_escape_md(kws)}`)" if reason else f"`{_escape_md(kws)}`"
            lines.append(
                f"| `{r.get('doc_date') or '-'}` | {_escape_md(str(r.get('doc_no') or '-'))} "
                f"| {_escape_md(str(r.get('title') or ''))} | {reason} | `{r.get('source') or '-'}` | `{r.get('uuid')}` |"
            )
        lines.append("")

    write_text_atomic(report_path, "\n".join(lines))


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="seedhost_consult_triage.py",
        description="Pre-OCR title triage worker for ข้อหารือ กวจ. using Seedhost's TYPHOON_API_KEY.",
    )
    parser.add_argument("--urls", type=Path, default=PROJECT_ROOT / "urls_consultations.txt")
    parser.add_argument("--env", type=Path, default=None)
    parser.add_argument("--out-json", type=Path, default=PROJECT_ROOT / "state" / "consult_triage.json")
    parser.add_argument("--out-report", type=Path, default=PROJECT_ROOT / "output" / "CONSULT_TRIAGE_REPORT.md")
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="HTTP timeout in seconds per Typhoon API request.",
    )
    parser.add_argument("--max-pages", type=int, default=200)
    parser.add_argument("--delay", type=float, default=1.5)
    parser.add_argument("--limit-batches", type=int, default=None)
    parser.add_argument("--provider", choices=["typhoon", "openrouter", "gemini"], default=None)
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--rules-only", action="store_true", help="Skip LLM API calls (deterministic rules only).")
    parser.add_argument("--force", action="store_true", help="Re-triage even UUIDs already cached.")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    if args.batch_size < 1:
        print("ERROR: --batch-size must be >= 1", file=sys.stderr)
        return 2

    env_path = args.env if args.env is not None else (PROJECT_ROOT / ".env")
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)

    cfg = load_config(project_root=PROJECT_ROOT, env_file=args.env, urls_file=args.urls, dry_run=True)
    targets = load_urls(cfg.urls_file)
    if not targets:
        print(f"No URLs found in {cfg.urls_file}", file=sys.stderr)
        return 0

    crawler = GProcurementCrawler(
        delay_min=cfg.request_delay_min,
        delay_max=cfg.request_delay_max,
        timeout=cfg.request_timeout,
        max_retries=cfg.max_retries,
        exclude_routine_notices=cfg.exclude_routine_notices,
        custom_exclude_keywords=cfg.exclude_keywords,
    )

    all_items: List[DocumentItem] = []
    source_urls: List[str] = []
    for target in targets:
        source_urls.append(target.url)
        res = crawler.crawl_category(
            target.category,
            target.url,
            max_pages=args.max_pages,
            min_year_ce=target.min_year_ce,
        )
        print(f"[CRAWL] {target.category}: pages={res.pages_crawled}, pdfs={len(res.items)}")
        all_items.extend(res.items)

    cache = _load_cache(args.out_json)
    cached_items: Dict[str, Dict[str, Any]] = cache.setdefault("items", {})
    pending_llm: List[DocumentItem] = []
    rule_skipped = 0
    reused = 0

    for it in all_items:
        uid = it.uuid.lower()
        base_rec = {
            "uuid": uid,
            "category": it.category,
            "title": it.title,
            "doc_no": it.doc_no,
            "doc_date": it.doc_date,
            "pdf_url": it.pdf_url,
        }
        if it.is_cancelled or it.is_excluded:
            cached_items[uid] = {
                **base_rec,
                "tier": "SKIP_EXPIRED",
                "reason": it.cancelled_reason or it.excluded_reason or "rule excluded",
                "keywords": [],
                "source": "rule",
            }
            rule_skipped += 1
            continue

        existing = cached_items.get(uid)
        if not args.force and isinstance(existing, dict) and existing.get("tier") in VALID_TIERS:
            if args.rules_only or existing.get("source") != "rules-only":
                reused += 1
                continue
        pending_llm.append(it)

    _save_cache(args.out_json, cache)
    print(f"[TRIAGE] total={len(all_items)} | rule_skipped={rule_skipped} | reused={reused} | pending={len(pending_llm)}")

    total_failed = 0
    if args.rules_only:
        for it in pending_llm:
            uid = it.uuid.lower()
            cached_items[uid] = {
                "uuid": uid,
                "category": it.category,
                "title": it.title,
                "doc_no": it.doc_no,
                "doc_date": it.doc_date,
                "pdf_url": it.pdf_url,
                "tier": "KEEP_CHECK",
                "reason": "rules-only mode (not yet triaged by Typhoon)",
                "keywords": [],
                "source": "rules-only",
            }
        _save_cache(args.out_json, cache)
    elif pending_llm:
        prov, api_key, base_url, model = resolve_llm_settings(provider=args.provider, model_override=args.model)
        if not api_key or api_key == "your_typhoon_api_key_here":
            print(
                f"ERROR: Missing valid API key for provider '{prov}'. Set TYPHOON_API_KEY in .env or pass --rules-only.",
                file=sys.stderr,
            )
            return 2

        from openai import OpenAI  # lazy import so --rules-only stays instant

        client = OpenAI(api_key=api_key, base_url=base_url, timeout=args.timeout, max_retries=0)
        total_batches = (len(pending_llm) + args.batch_size - 1) // args.batch_size
        if args.limit_batches is not None:
            total_batches = min(total_batches, max(0, args.limit_batches))

        for b_idx in range(total_batches):
            chunk = pending_llm[b_idx * args.batch_size : (b_idx + 1) * args.batch_size]
            if b_idx > 0 and args.delay > 0:
                time.sleep(args.delay)
            print(f"[LLM] Batch {b_idx + 1}/{total_batches} ({len(chunk)} items) via {prov}/{model} ...")
            triage_map, failed_uuids = _triage_chunk_with_split(client, model, chunk)
            total_failed += len(failed_uuids)
            updated_any = False
            for it in chunk:
                uid = it.uuid.lower()
                if uid in failed_uuids:
                    # Leave failed items uncached so the next run retries them cleanly
                    continue
                got = triage_map.get(uid)
                if got:
                    cached_items[uid] = {
                        "uuid": uid,
                        "category": it.category,
                        "title": it.title,
                        "doc_no": it.doc_no,
                        "doc_date": it.doc_date,
                        "pdf_url": it.pdf_url,
                        "tier": got["tier"],
                        "reason": got["reason"],
                        "keywords": got["keywords"],
                        "source": f"{prov}:{model}",
                    }
                else:
                    # Safety fallback: never silently drop a consultation missing from LLM output
                    cached_items[uid] = {
                        "uuid": uid,
                        "category": it.category,
                        "title": it.title,
                        "doc_no": it.doc_no,
                        "doc_date": it.doc_date,
                        "pdf_url": it.pdf_url,
                        "tier": "KEEP_CHECK",
                        "reason": "missing from LLM batch response (safe fallback)",
                        "keywords": [],
                        "source": "fallback",
                    }
                updated_any = True
            if updated_any:
                _save_cache(args.out_json, cache)

    _write_report(args.out_report, cache, source_urls)

    tier_counts = {"KEEP_CORE": 0, "KEEP_CHECK": 0, "SKIP_EXPIRED": 0}
    for rec in cached_items.values():
        t = str(rec.get("tier") or "KEEP_CHECK").upper()
        tier_counts[t] = tier_counts.get(t, 0) + 1

    failed_suffix = f" | failed={total_failed}" if total_failed > 0 else ""
    print(
        f"[DONE] Saved {args.out_json} & {args.out_report} | "
        f"KEEP_CORE={tier_counts['KEEP_CORE']} | KEEP_CHECK={tier_counts['KEEP_CHECK']} | SKIP_EXPIRED={tier_counts['SKIP_EXPIRED']}"
        f"{failed_suffix}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
