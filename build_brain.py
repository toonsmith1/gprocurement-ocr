#!/usr/bin/env python3
"""build_brain.py: Build the Neuro-Link legal brain (Obsidian Vault + neuro_graph.json).

Reads already-OCR'd Markdown documents from output/<category>/ and cancelled records
from state/processed.json — zero re-downloading and zero re-OCR.

Usage:
    python build_brain.py                       # Hybrid Rule + AI (default: Typhoon 2.5 free)
    python build_brain.py --no-ai               # Instant 100% free Rule-based graph only
    python build_brain.py --provider openrouter # Switch AI provider (typhoon | openrouter | gemini)
    python build_brain.py --limit 5             # AI-enrich at most 5 new documents this run
    python build_brain.py --force-ai            # Re-run AI enrichment ignoring cache
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from src.brain.ai_linker import AiLegalLinker, resolve_llm_settings
from src.brain.graph import (
    apply_ignore_and_redirect_overrides,
    apply_legal_overrides,
    build_neuro_graph_json,
    compute_and_record_changelog,
    compute_cascade_stale_warnings,
    discover_deterministic_synapses,
    load_neurons_from_project,
    resolve_bidirectional_synapses,
)
from src.brain.models import BrainConfig, default_fiscal_year_cutoff_be
from src.brain.vault_writer import write_vault

PROJECT_ROOT = Path(__file__).resolve().parent


def setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    if not verbose:
        for noisy in ("urllib3", "httpx", "httpx2", "httpcore", "httpcore2", "openai"):
            logging.getLogger(noisy).setLevel(logging.WARNING)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="build_brain.py",
        description="Build the Neuro-Link legal knowledge graph (vault/ + neuro_graph.json) from output/.",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Skip AI API calls and build/refresh the brain using deterministic rules + existing cache only.",
    )
    parser.add_argument(
        "--force-ai",
        action="store_true",
        help="Re-run AI enrichment for all documents, ignoring state/brain_enrichment.json cache.",
    )
    parser.add_argument(
        "--provider",
        choices=["typhoon", "openrouter", "gemini"],
        default=None,
        help="Override LLM_PROVIDER from .env (default: typhoon).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Override LLM_MODEL from .env.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Maximum number of uncached documents to send to AI in this run.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Input directory containing category .md folders (default: ./output or OUTPUT_DIR in .env).",
    )
    parser.add_argument(
        "--vault-dir",
        type=Path,
        default=None,
        help="Output Obsidian vault directory (default: ./vault or VAULT_DIR in .env).",
    )
    parser.add_argument(
        "--digest-ids",
        type=str,
        default=None,
        help="Comma-separated neuron IDs newly enriched today to write 99_System/Daily_Digest/YYYY-MM-DD.md (pass '' for empty digest).",
    )
    parser.add_argument(
        "--digest-date",
        type=str,
        default=None,
        help="Date label YYYY-MM-DD for Daily Digest (default: today).",
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=None,
        help="Path to .env file (default: ./.env).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be >= 1")
    return args


def _resolve_path(base: Path, raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (base / p)


def _load_previous_graph(vault_dir: Path) -> Optional[Dict[str, Any]]:
    graph_path = vault_dir / "99_System" / "neuro_graph.json"
    if not graph_path.exists():
        return None
    try:
        loaded = json.loads(graph_path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


def build_config(args: argparse.Namespace) -> BrainConfig:
    env_path = args.env if args.env is not None else (PROJECT_ROOT / ".env")
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)

    prov, api_key, base_url, model = resolve_llm_settings(
        provider=args.provider,
        model_override=args.model,
    )

    output_dir = (
        args.output_dir
        if args.output_dir is not None
        else _resolve_path(PROJECT_ROOT, os.getenv("OUTPUT_DIR", "output"))
    )
    vault_dir = (
        args.vault_dir
        if args.vault_dir is not None
        else _resolve_path(PROJECT_ROOT, os.getenv("VAULT_DIR", "vault"))
    )

    try:
        llm_delay = max(0.0, float(os.getenv("LLM_DELAY", "1.5")))
    except ValueError:
        llm_delay = 1.5

    raw_fy_cutoff = os.getenv("FISCAL_YEAR_CUTOFF_BE", "").strip()
    try:
        fiscal_year_cutoff_be = int(raw_fy_cutoff) if raw_fy_cutoff else default_fiscal_year_cutoff_be()
    except ValueError:
        fiscal_year_cutoff_be = default_fiscal_year_cutoff_be()

    ignore_en = os.getenv("IGNORE_EN_TRANSLATIONS", "true").strip().lower() not in {"0", "false", "no", "off"}

    return BrainConfig(
        project_root=PROJECT_ROOT,
        output_dir=output_dir,
        state_file=_resolve_path(PROJECT_ROOT, os.getenv("STATE_FILE", "state/processed.json")),
        vault_dir=vault_dir,
        enrichment_cache_file=_resolve_path(
            PROJECT_ROOT, os.getenv("BRAIN_CACHE_FILE", "state/brain_enrichment.json")
        ),
        overrides_file=_resolve_path(
            PROJECT_ROOT, os.getenv("LEGAL_OVERRIDES_FILE", "state/legal_overrides.yaml")
        ),
        changelog_file=_resolve_path(
            PROJECT_ROOT, os.getenv("LEGAL_CHANGELOG_FILE", "state/legal_changelog.json")
        ),
        llm_provider=prov,
        llm_api_key=api_key,
        llm_base_url=base_url,
        llm_model=model,
        llm_delay=llm_delay,
        no_ai=args.no_ai,
        force_ai=args.force_ai,
        limit=args.limit,
        fiscal_year_cutoff_be=fiscal_year_cutoff_be,
        ignore_english_translations=ignore_en,
    )


def run(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    setup_logging(args.verbose)
    logger = logging.getLogger(__name__)
    config = build_config(args)

    started = time.monotonic()
    logger.info(
        "Building Neuro-Link Brain | vault=%s | mode=%s | provider=%s (%s)",
        config.vault_dir,
        "RULE+CACHE ONLY (--no-ai)" if config.no_ai else "HYBRID RULE+AI",
        config.llm_provider,
        config.llm_model,
    )

    prev_graph = _load_previous_graph(config.vault_dir)
    neurons = load_neurons_from_project(config)
    if not neurons:
        logger.warning("No Markdown documents found in %s. Run python run.py first.", config.output_dir)
        return 0

    logger.info("Loaded %d neuron(s) from output/, CANCELLED_INDEX.md, and state/processed.json", len(neurons))

    linker = AiLegalLinker(config)
    try:
        from_cache, called_api, failed = linker.enrich_neurons(neurons)
    except ValueError as exc:
        logger.error("%s", exc)
        return 2

    neurons, ignored_count = apply_ignore_and_redirect_overrides(
        neurons,
        config.overrides_file,
        ignore_english_translations=config.ignore_english_translations,
    )
    discover_deterministic_synapses(neurons)
    resolve_bidirectional_synapses(neurons)
    overrides_applied = apply_legal_overrides(neurons, config.overrides_file)
    cascade_flagged = compute_cascade_stale_warnings(neurons)
    graph_data = build_neuro_graph_json(neurons)

    date_label = args.digest_date or datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
    today_legal_events, changelog_history = compute_and_record_changelog(
        prev_graph,
        graph_data,
        config.changelog_file,
        date_label,
    )

    digest_ids: Optional[List[str]] = None
    if args.digest_ids is not None:
        digest_ids = [x.strip() for x in args.digest_ids.split(",") if x.strip()]

    written = write_vault(
        config.vault_dir,
        neurons,
        graph_data,
        daily_digest_ids=digest_ids,
        digest_date=date_label,
        changelog_history=changelog_history,
        today_legal_events=today_legal_events,
    )

    elapsed = time.monotonic() - started
    meta = graph_data["meta"]
    sc = meta["status_counts"]
    print()
    print("-" * 88)
    print(f"Neuro-Link Brain Built — finished in {elapsed:.1f}s")
    print(f"  Vault directory    : {config.vault_dir}")
    print(f"  Memory neurons     : {written['memory_neurons']} (🟢 active={sc.get('active', 0)}, 🟡 amended={sc.get('amended', 0)}, 🔴 superseded={sc.get('superseded', 0)}, 🔴 cancelled={sc.get('cancelled', 0)})")
    print(f"  Topic hubs         : {written['topic_hubs']} (00_MOC/หัวข้อ/)")
    print(f"  Section hubs       : {written['section_hubs']} (00_MOC/มาตรา/)")
    print(f"  Year hubs          : {written['year_hubs']} (00_MOC/รายปี/)")
    print(f"  Total synapses     : {meta['total_synapses']}")
    print(f"  Amendment chains   : {len(graph_data['chains']['amendments'])}")
    print(f"  Supersession chains: {len(graph_data['chains']['supersessions'])}")
    print(f"  Lifecycle guards   : overrides={overrides_applied}, ignored={ignored_count}, cascade_needs_review={cascade_flagged}, legal_changes_today={len(today_legal_events)}")
    print(f"  AI enrichment      : cached={from_cache}, api_calls={called_api}, failed={failed}")
    print(f"  Cortex entry point : {config.vault_dir / '00_MOC' / 'BRAIN_MAP.md'}")
    print(f"  Legal changelog    : {config.vault_dir / '00_MOC' / 'LEGAL_CHANGELOG.md'}")
    print(f"  Graph JSON         : {config.vault_dir / '99_System' / 'neuro_graph.json'}")
    print("-" * 88)
    return 1 if failed > 0 else 0


if __name__ == "__main__":
    sys.exit(run())
