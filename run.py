#!/usr/bin/env python3
"""gprocurement-ocr: Automated PDF crawler + Typhoon OCR to Markdown pipeline.

Usage:
    python run.py                   # Run full pipeline for all categories in urls.txt
    python run.py --dry-run         # Preview categories, pagination, new & cancelled docs
    python run.py --limit 3         # Download & OCR at most 3 new documents
    python run.py --dry-run --limit 5
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None  # type: ignore

from src.config import Config, load_config
from src.crawler import CrawlResult, DocumentItem, GProcurementCrawler
from src.exclude import describe_filter_status
from src.ocr import TyphoonOcrProcessor, save_ocr_outputs
from src.state import StateStore
from src.sync_rclone import RcloneSyncResult, sync_output_with_rclone
from src.urls_loader import load_urls

PROJECT_ROOT = Path(__file__).resolve().parent


@contextlib.contextmanager
def _single_instance_lock(lock_path: Path) -> Iterator[None]:
    """Acquire a non-blocking exclusive lock so two live runs never overlap."""
    if fcntl is None:
        yield
        return
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = lock_path.open("a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(
                f"Another gprocurement-ocr instance is already running (lock: {lock_path})."
            )
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()


@dataclass
class RunStats:
    categories: int = 0
    pages_crawled: int = 0
    total_found: int = 0
    non_pdf_skipped: int = 0
    already_handled: int = 0
    cancelled_skipped: int = 0
    excluded_skipped: int = 0
    revoked_after_ocr: int = 0
    ocr_succeeded: int = 0
    ocr_failed: int = 0
    would_process: int = 0
    deferred_by_limit: int = 0


def setup_logging(log_file: Path, *, dry_run: bool, verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if not dry_run:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(level=level, format=fmt, datefmt=datefmt, handlers=handlers, force=True)
    # Keep noisy third-party HTTP loggers quiet unless verbose
    if not verbose:
        logging.getLogger("urllib3").setLevel(logging.WARNING)
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        logging.getLogger("openai").setLevel(logging.WARNING)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="Crawl PDFs from www.gprocurement.go.th and convert to Markdown via Typhoon OCR.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Crawl and list all pages/items (including cancelled & excluded detection) without downloading, OCRing, or mutating state.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Maximum number of new active PDFs to process in this run (or preview in --dry-run).",
    )
    parser.add_argument(
        "--min-year",
        type=int,
        default=None,
        metavar="YEAR",
        help="Optional minimum document year (accepts BE like 2567 or CE like 2024). Older docs are skipped pre-OCR.",
    )
    parser.add_argument(
        "--triage-file",
        type=Path,
        default=None,
        metavar="PATH",
        help="Optional consultation triage JSON (e.g. state/consult_triage.json) to filter and prioritize KEEP_CORE first.",
    )
    parser.add_argument(
        "--triage-tiers",
        type=str,
        default=None,
        metavar="TIERS",
        help="Comma-separated allowed triage tiers when --triage-file is set (default: KEEP_CORE,KEEP_CHECK).",
    )
    parser.add_argument(
        "--urls",
        type=Path,
        default=None,
        metavar="PATH",
        help="Path to urls.txt (default: ./urls.txt).",
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=None,
        metavar="PATH",
        help="Path to .env file (default: ./.env).",
    )
    parser.add_argument(
        "--no-exclude",
        action="store_true",
        help="Disable routine-notice exclusion filter (training invitations, individual debarment orders, etc.) for this run.",
    )
    parser.add_argument(
        "--no-sync",
        action="store_true",
        help="Skip automatic post-OCR Google Drive upload via rclone for this run.",
    )
    parser.add_argument(
        "--rebuild-cancelled-index",
        action="store_true",
        help="Rebuild output/CANCELLED_INDEX.md (and EXCLUDED_INDEX.md if applicable) from state/processed.json and exit.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer (>= 1)")
    return args


def _load_triage_map(triage_file: Optional[Path]) -> Dict[str, Dict[str, Any]]:
    if triage_file is None or not triage_file.exists():
        return {}
    try:
        raw = json.loads(triage_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logging.getLogger(__name__).warning("Failed reading triage file %s: %s", triage_file, exc)
        return {}
    items = raw.get("items", raw) if isinstance(raw, dict) else {}
    if not isinstance(items, dict):
        return {}
    return {str(k).strip().lower(): v for k, v in items.items() if isinstance(v, dict)}


def _apply_triage_filter(
    items: List[DocumentItem],
    triage_map: Dict[str, Dict[str, Any]],
    allowed_tiers: Sequence[str],
) -> List[DocumentItem]:
    if not triage_map:
        return items
    allowed = {t.strip().upper() for t in allowed_tiers if t.strip()}
    tier_rank = {"KEEP_CORE": 0, "KEEP_CHECK": 1}

    for it in items:
        if it.is_cancelled or it.is_excluded:
            continue
        rec = triage_map.get(it.uuid.lower())
        if not rec:
            continue
        tier = str(rec.get("tier") or "").strip().upper()
        if not tier:
            continue
        if tier not in allowed:
            reason = str(rec.get("reason") or "filtered by consultation triage").strip()
            it.excluded_reason = f"Triage {tier}: {reason}"

    def _sort_key(it: DocumentItem) -> int:
        rec = triage_map.get(it.uuid.lower())
        if not rec:
            return 2
        tier = str(rec.get("tier") or "").strip().upper()
        return tier_rank.get(tier, 3)

    # Python's Timsort is stable: preserves portal order inside each priority tier
    return sorted(items, key=_sort_key)


def _print_dry_run_category(
    crawl_res: CrawlResult,
    state: StateStore,
    stats: RunStats,
    limit: Optional[int],
    *,
    exclude_active: bool = True,
) -> None:
    print()
    print("=" * 88)
    print(f"Category : {crawl_res.category}")
    print(f"Start URL: {crawl_res.start_url}")
    print(f"Pages    : {crawl_res.pages_crawled} | PDFs found: {len(crawl_res.items)}")
    if crawl_res.non_pdf_skipped:
        print(f"Non-PDF WCM links skipped: {crawl_res.non_pdf_skipped}")
    print("=" * 88)

    for idx, item in enumerate(crawl_res.items, start=1):
        prev_status = state.get_status(item.uuid)
        if prev_status == "done" and item.is_cancelled:
            tag = "REVOKE_AFTER_OCR"
            stats.revoked_after_ocr += 1
        elif prev_status == "done":
            tag = "SKIP_DONE"
            stats.already_handled += 1
        elif prev_status == "revoked_after_ocr":
            tag = "REVOKED(saved)"
            stats.already_handled += 1
        elif prev_status == "skipped_cancelled":
            tag = "SKIP_CANCELLED(saved)"
            stats.already_handled += 1
        elif prev_status == "skipped_excluded" and exclude_active:
            tag = "SKIP_EXCLUDED(saved)"
            stats.already_handled += 1
        elif item.is_cancelled:
            tag = "SKIP_CANCELLED"
            stats.cancelled_skipped += 1
        elif item.is_excluded:
            tag = "SKIP_EXCLUDED"
            stats.excluded_skipped += 1
        elif limit is not None and stats.would_process >= limit:
            tag = "DEFERRED(limit)"
            stats.deferred_by_limit += 1
        else:
            tag = "WOULD_OCR"
            stats.would_process += 1

        date_str = item.doc_date or "----------"
        print(f"  {idx:3d}. [p.{item.page_num}] [{tag:<21}] [{date_str}] {item.title}")
        print(f"       UUID: {item.uuid} | File: {item.filename}")
        if item.is_cancelled:
            print(f"       Reason: {item.cancelled_reason}")
        elif item.is_excluded:
            print(f"       Reason: {item.excluded_reason}")


def _process_category_live(
    crawl_res: CrawlResult,
    config: Config,
    crawler: GProcurementCrawler,
    ocr: TyphoonOcrProcessor,
    state: StateStore,
    stats: RunStats,
) -> bool:
    """Process items in a category. Returns True if --limit was reached."""
    logger = logging.getLogger(__name__)
    cancelled_updated = False
    excluded_updated = False
    exclude_active = config.exclude_routine_notices or bool(config.exclude_keywords)

    for item in crawl_res.items:
        prev_status = state.get_status(item.uuid)
        # Retroactive cancellation check: a previously OCR'd document was later marked cancelled on site
        if prev_status == "done" and item.is_cancelled:
            logger.warning(
                "[%s] REVOKED AFTER OCR: %s (UUID: %s) | Reason: %s — preserving historical .md and updating CANCELLED_INDEX.md",
                item.category,
                item.title,
                item.uuid,
                item.cancelled_reason,
            )
            state.mark_revoked_after_ocr(
                uuid=item.uuid,
                category=item.category,
                title=item.title,
                doc_no=item.doc_no,
                doc_date=item.doc_date,
                filename=item.filename,
                pdf_url=item.pdf_url,
                reason=item.cancelled_reason or "Retroactively cancelled on site",
            )
            cancelled_updated = True
            stats.revoked_after_ocr += 1
            continue

        if state.is_handled(item.uuid, include_excluded=exclude_active):
            stats.already_handled += 1
            logger.debug("Skipping already handled UUID %s (%s)", item.uuid, prev_status)
            continue

        if item.is_cancelled:
            logger.info(
                "[%s] SKIP CANCELLED: %s | Reason: %s",
                item.category,
                item.title,
                item.cancelled_reason,
            )
            state.mark_skipped_cancelled(
                uuid=item.uuid,
                category=item.category,
                title=item.title,
                doc_no=item.doc_no,
                doc_date=item.doc_date,
                filename=item.filename,
                pdf_url=item.pdf_url,
                reason=item.cancelled_reason or "Cancelled document",
            )
            cancelled_updated = True
            stats.cancelled_skipped += 1
            continue

        if item.is_excluded:
            logger.info(
                "[%s] SKIP EXCLUDED: %s | Reason: %s",
                item.category,
                item.title,
                item.excluded_reason,
            )
            state.mark_skipped_excluded(
                uuid=item.uuid,
                category=item.category,
                title=item.title,
                doc_no=item.doc_no,
                doc_date=item.doc_date,
                filename=item.filename,
                pdf_url=item.pdf_url,
                reason=item.excluded_reason or "Excluded routine notice",
            )
            excluded_updated = True
            stats.excluded_skipped += 1
            continue

        if config.limit is not None and (stats.ocr_succeeded + stats.ocr_failed) >= config.limit:
            stats.deferred_by_limit += 1
            continue

        _process_single_document(item, config, crawler, ocr, state, stats)

    if cancelled_updated:
        count = state.write_cancelled_index(config.cancelled_index_path)
        logger.info("Updated %s (%d cancelled entries total)", config.cancelled_index_path, count)

    if excluded_updated:
        count = state.write_excluded_index(config.excluded_index_path)
        logger.info("Updated %s (%d excluded entries total)", config.excluded_index_path, count)

    return config.limit is not None and (stats.ocr_succeeded + stats.ocr_failed) >= config.limit


def _process_single_document(
    item: DocumentItem,
    config: Config,
    crawler: GProcurementCrawler,
    ocr: TyphoonOcrProcessor,
    state: StateStore,
    stats: RunStats,
) -> None:
    logger = logging.getLogger(__name__)
    logger.info("[%s] Processing: %s (UUID: %s)", item.category, item.title, item.uuid)

    pdf_path = config.tmp_dir / item.category / f"{item.uuid}.pdf"
    output_cat_dir = config.output_dir / item.category

    try:
        crawler.download_pdf(item, pdf_path)
        ocr_result = ocr.ocr_pdf(pdf_path, item)
        written_paths = save_ocr_outputs(
            item,
            ocr_result,
            output_cat_dir,
            ocr_model=config.typhoon_ocr_model,
            split_output=config.ocr_split_output,
            chunk_size=config.ocr_chunk_size,
        )
        primary_md_path = written_paths[0]

        try:
            rel_md_path = str(primary_md_path.relative_to(config.project_root))
        except ValueError:
            rel_md_path = str(primary_md_path)

        state.mark_done(
            uuid=item.uuid,
            category=item.category,
            title=item.title,
            doc_no=item.doc_no,
            doc_date=item.doc_date,
            filename=item.filename,
            pdf_url=item.pdf_url,
            md_path=rel_md_path,
            pages=ocr_result.pages,
            ocr_model=config.typhoon_ocr_model,
        )
        # Clean up per-page checkpoints only after final .md and state are safely saved
        ocr.cleanup_checkpoint(item.uuid)

        stats.ocr_succeeded += 1
        extra_files = f" (+{len(written_paths) - 1} part files)" if len(written_paths) > 1 else ""
        logger.info(
            "[%s] DONE (%d pages) -> %s%s",
            item.category,
            ocr_result.pages,
            rel_md_path,
            extra_files,
        )

        if not config.keep_pdf:
            pdf_path.unlink(missing_ok=True)
            logger.debug("Deleted temporary PDF: %s", pdf_path)
    except Exception as exc:
        stats.ocr_failed += 1
        logger.exception("[%s] FAILED %s (UUID: %s): %s", item.category, item.title, item.uuid, exc)
        state.mark_failed(
            uuid=item.uuid,
            category=item.category,
            title=item.title,
            doc_no=item.doc_no,
            doc_date=item.doc_date,
            filename=item.filename,
            pdf_url=item.pdf_url,
            error=str(exc),
        )
        if not config.keep_pdf:
            pdf_path.unlink(missing_ok=True)


def run(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    try:
        config = load_config(
            project_root=PROJECT_ROOT,
            env_file=args.env,
            urls_file=args.urls,
            dry_run=args.dry_run,
            limit=args.limit,
            disable_exclude=args.no_exclude,
            disable_sync=args.no_sync,
            min_year=args.min_year,
            triage_file=args.triage_file,
            triage_tiers=args.triage_tiers,
        )
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    setup_logging(config.log_file, dry_run=config.dry_run, verbose=args.verbose)
    logger = logging.getLogger(__name__)

    state = StateStore(config.state_file)

    if args.rebuild_cancelled_index:
        count = state.write_cancelled_index(config.cancelled_index_path)
        logger.info("Rebuilt %s (%d entries)", config.cancelled_index_path, count)
        if state.get_excluded_items():
            ex_count = state.write_excluded_index(config.excluded_index_path)
            logger.info("Rebuilt %s (%d entries)", config.excluded_index_path, ex_count)
        return 0

    if not config.dry_run:
        try:
            config.validate_for_ocr()
        except ValueError as exc:
            logger.error("%s", exc)
            return 2

    try:
        targets = load_urls(config.urls_file)
    except (FileNotFoundError, ValueError) as exc:
        logger.error("Failed to load URLs: %s", exc)
        return 2

    if not targets:
        logger.warning("No URLs found in %s. Nothing to do.", config.urls_file)
        return 0

    mode_label = "DRY-RUN" if config.dry_run else "LIVE OCR"
    lock_ctx = (
        contextlib.nullcontext()
        if config.dry_run
        else _single_instance_lock(config.state_file.parent / "run.lock")
    )
    try:
        with lock_ctx:
            return _execute_run(config, targets, state, mode_label)
    except RuntimeError as exc:
        logger.error("%s", exc)
        return 3


def _execute_run(
    config: Config,
    targets: List,
    state: StateStore,
    mode_label: str,
) -> int:
    logger = logging.getLogger(__name__)
    filter_desc = describe_filter_status(
        enable_builtin=config.exclude_routine_notices,
        custom_keywords=config.exclude_keywords,
    )
    triage_map = _load_triage_map(config.triage_file)
    triage_desc = (
        f"{len(triage_map)} cached ({','.join(config.triage_tiers)})"
        if triage_map
        else "off"
    )
    logger.info(
        "Starting gprocurement-ocr [%s] | categories=%d | delay=%.1f-%.1fs | chunk=%d (cooldown %.1fs) | filter=%s | min_year=%s | triage=%s | rclone_sync=%s | limit=%s | keep_pdf=%s",
        mode_label,
        len(targets),
        config.request_delay_min,
        config.request_delay_max,
        config.ocr_chunk_size,
        config.ocr_chunk_cooldown,
        filter_desc,
        f"{config.min_year_ce + 543}/{config.min_year_ce}" if config.min_year_ce else "off",
        triage_desc,
        "on" if (config.rclone_auto_sync and not config.dry_run) else "off",
        config.limit if config.limit is not None else "unlimited",
        config.keep_pdf,
    )

    crawler = GProcurementCrawler(
        delay_min=config.request_delay_min,
        delay_max=config.request_delay_max,
        timeout=config.request_timeout,
        max_retries=config.max_retries,
        exclude_routine_notices=config.exclude_routine_notices,
        custom_exclude_keywords=config.exclude_keywords,
    )

    ocr: Optional[TyphoonOcrProcessor] = None
    if not config.dry_run:
        ocr = TyphoonOcrProcessor(
            api_key=config.typhoon_api_key,
            model=config.typhoon_ocr_model,
            base_url=config.typhoon_base_url,
            dpi=config.pdf_render_dpi,
            max_image_dim=config.pdf_max_image_dim,
            page_delay=config.ocr_page_delay,
            chunk_size=config.ocr_chunk_size,
            chunk_cooldown=config.ocr_chunk_cooldown,
            checkpoint_dir=config.checkpoint_dir,
            checkpoint_resume=config.ocr_checkpoint_resume,
            max_retries=config.max_retries,
        )

    stats = RunStats()
    started = time.monotonic()
    exclude_active = config.exclude_routine_notices or bool(config.exclude_keywords)

    for target in targets:
        stats.categories += 1
        effective_min_year = config.min_year_ce if config.min_year_ce is not None else target.min_year_ce
        try:
            crawl_res = crawler.crawl_category(
                target.category,
                target.url,
                min_year_ce=effective_min_year,
            )
        except Exception as exc:
            logger.exception("Failed crawling category '%s' (%s): %s", target.category, target.url, exc)
            continue

        if triage_map:
            ordered_items = _apply_triage_filter(
                crawl_res.items, triage_map, config.triage_tiers
            )
            crawl_res = CrawlResult(
                category=crawl_res.category,
                start_url=crawl_res.start_url,
                pages_crawled=crawl_res.pages_crawled,
                items=ordered_items,
                non_pdf_skipped=crawl_res.non_pdf_skipped,
            )

        stats.pages_crawled += crawl_res.pages_crawled
        stats.total_found += len(crawl_res.items)
        stats.non_pdf_skipped += crawl_res.non_pdf_skipped

        if config.dry_run:
            _print_dry_run_category(
                crawl_res,
                state,
                stats,
                config.limit,
                exclude_active=exclude_active or bool(effective_min_year) or bool(triage_map),
            )
        else:
            assert ocr is not None
            limit_reached = _process_category_live(crawl_res, config, crawler, ocr, state, stats)
            if limit_reached:
                logger.info("Reached --limit %d; stopping remaining categories.", config.limit)
                break

    sync_res: Optional[RcloneSyncResult] = None
    if not config.dry_run and config.rclone_auto_sync:
        sync_res = sync_output_with_rclone(config.output_dir, config.rclone_dest)

    elapsed = time.monotonic() - started
    print()
    print("-" * 88)
    print(f"Summary ({mode_label}) — finished in {elapsed:.1f}s")
    print(f"  Categories crawled   : {stats.categories}")
    print(f"  Pages traversed      : {stats.pages_crawled}")
    print(f"  Total PDFs found     : {stats.total_found}")
    if stats.non_pdf_skipped:
        print(f"  Non-PDF links skipped: {stats.non_pdf_skipped}")
    print(f"  Already handled      : {stats.already_handled}")
    print(f"  Cancelled (skipped)  : {stats.cancelled_skipped}")
    if stats.excluded_skipped:
        print(f"  Excluded (filtered)  : {stats.excluded_skipped}")
    if stats.revoked_after_ocr:
        print(f"  Revoked (after OCR)  : {stats.revoked_after_ocr}")
    if config.dry_run:
        print(f"  New (would OCR)      : {stats.would_process}")
        if stats.deferred_by_limit:
            print(f"  Deferred by --limit  : {stats.deferred_by_limit}")
    else:
        print(f"  OCR succeeded        : {stats.ocr_succeeded}")
        print(f"  OCR failed           : {stats.ocr_failed}")
        if stats.deferred_by_limit:
            print(f"  Deferred by --limit  : {stats.deferred_by_limit}")
        if sync_res is not None:
            status_word = "OK" if sync_res.succeeded else ("SKIPPED" if not sync_res.attempted else "FAILED")
            print(f"  Rclone Drive sync    : [{status_word}] {sync_res.message}")
    print("-" * 88)

    return 1 if stats.ocr_failed > 0 else 0


if __name__ == "__main__":
    sys.exit(run())
