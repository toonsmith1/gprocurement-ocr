"""Configuration loader for gprocurement-ocr."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence, Tuple

from dotenv import load_dotenv

from .exclude import load_custom_exclude_keywords
from .urls_loader import normalize_year_to_ce


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _parse_float(value: Optional[str], default: float) -> float:
    if value is None or not value.strip():
        return default
    try:
        return float(value.strip())
    except ValueError:
        return default


def _parse_int(value: Optional[str], default: int) -> int:
    if value is None or not value.strip():
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


def _parse_tiers(value: Optional[Sequence[str] | str], default: Tuple[str, ...] = ("KEEP_CORE", "KEEP_CHECK")) -> Tuple[str, ...]:
    if value is None:
        return default
    if isinstance(value, str):
        parts = [p.strip().upper() for p in value.split(",") if p.strip()]
    else:
        parts = [str(p).strip().upper() for p in value if str(p).strip()]
    return tuple(dict.fromkeys(parts)) if parts else default


@dataclass
class Config:
    project_root: Path
    urls_file: Path
    output_dir: Path
    state_file: Path
    tmp_dir: Path
    log_file: Path

    typhoon_api_key: str
    typhoon_ocr_model: str
    typhoon_base_url: str

    keep_pdf: bool
    request_delay_min: float
    request_delay_max: float
    ocr_page_delay: float
    ocr_chunk_size: int
    ocr_chunk_cooldown: float
    ocr_checkpoint_resume: bool
    ocr_split_output: bool
    pdf_render_dpi: int
    pdf_max_image_dim: int
    request_timeout: int
    max_retries: int

    exclude_routine_notices: bool = True
    exclude_keywords: Tuple[str, ...] = field(default_factory=tuple)

    rclone_auto_sync: bool = True
    rclone_dest: str = ""

    dry_run: bool = False
    limit: Optional[int] = None
    min_year_ce: Optional[int] = None
    triage_file: Optional[Path] = None
    triage_tiers: Tuple[str, ...] = ("KEEP_CORE", "KEEP_CHECK")

    @property
    def cancelled_index_path(self) -> Path:
        return self.output_dir / "CANCELLED_INDEX.md"

    @property
    def excluded_index_path(self) -> Path:
        return self.output_dir / "EXCLUDED_INDEX.md"

    @property
    def checkpoint_dir(self) -> Path:
        return self.state_file.parent / "checkpoints"

    def validate_for_ocr(self) -> None:
        """Raise ValueError if Typhoon API key is missing or still placeholder."""
        key = (self.typhoon_api_key or "").strip()
        if not key or key == "your_typhoon_api_key_here":
            raise ValueError(
                "Missing valid TYPHOON_API_KEY in .env (or environment). "
                "Copy .env.example to .env and set TYPHOON_API_KEY before running without --dry-run."
            )


def _resolve_path(base: Path, raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (base / p)


def load_config(
    project_root: Path,
    env_file: Optional[Path] = None,
    urls_file: Optional[Path] = None,
    dry_run: bool = False,
    limit: Optional[int] = None,
    disable_exclude: bool = False,
    disable_sync: bool = False,
    min_year: Optional[int] = None,
    triage_file: Optional[Path] = None,
    triage_tiers: Optional[Sequence[str] | str] = None,
) -> Config:
    """Load runtime configuration from .env and environment variables."""
    env_path = env_file if env_file is not None else (project_root / ".env")
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)

    delay_min = max(0.0, _parse_float(os.getenv("REQUEST_DELAY_MIN"), 2.0))
    delay_max = max(delay_min, _parse_float(os.getenv("REQUEST_DELAY_MAX"), 5.0))

    api_key = (
        os.getenv("TYPHOON_API_KEY")
        or os.getenv("TYPHOON_OCR_API_KEY")
        or ""
    ).strip()

    urls_path = (
        urls_file
        if urls_file is not None
        else _resolve_path(project_root, os.getenv("URLS_FILE", "urls.txt"))
    )

    if disable_exclude:
        exclude_routine = False
        custom_keywords: Tuple[str, ...] = ()
    else:
        exclude_routine = _parse_bool(os.getenv("EXCLUDE_ROUTINE_NOTICES"), default=True)
        kw_file_raw = os.getenv("EXCLUDE_KEYWORDS_FILE", "exclude_keywords.txt").strip()
        kw_file = _resolve_path(project_root, kw_file_raw) if kw_file_raw else None
        custom_keywords = tuple(
            load_custom_exclude_keywords(
                env_keywords=os.getenv("EXCLUDE_KEYWORDS", ""),
                keywords_file=kw_file,
            )
        )

    rclone_auto_sync = False if disable_sync else _parse_bool(os.getenv("RCLONE_AUTO_SYNC"), default=True)
    rclone_dest = (os.getenv("RCLONE_DEST") or "").strip()

    raw_min_year: Optional[int | str] = min_year if min_year is not None else os.getenv("MIN_YEAR")
    min_year_ce = normalize_year_to_ce(raw_min_year) if raw_min_year not in (None, "") else None

    if triage_file is not None:
        resolved_triage_file: Optional[Path] = _resolve_path(project_root, str(triage_file))
    else:
        env_triage = (os.getenv("TRIAGE_FILE") or "").strip()
        resolved_triage_file = _resolve_path(project_root, env_triage) if env_triage else None

    resolved_tiers = _parse_tiers(
        triage_tiers if triage_tiers is not None else os.getenv("CONSULT_TRIAGE_TIERS"),
        default=("KEEP_CORE", "KEEP_CHECK"),
    )

    return Config(
        project_root=project_root,
        urls_file=urls_path,
        output_dir=_resolve_path(project_root, os.getenv("OUTPUT_DIR", "output")),
        state_file=_resolve_path(project_root, os.getenv("STATE_FILE", "state/processed.json")),
        tmp_dir=_resolve_path(project_root, os.getenv("TMP_DIR", "tmp_pdfs")),
        log_file=_resolve_path(project_root, os.getenv("LOG_FILE", "logs/run.log")),
        typhoon_api_key=api_key,
        typhoon_ocr_model=os.getenv("TYPHOON_OCR_MODEL", "typhoon-ocr").strip() or "typhoon-ocr",
        typhoon_base_url=os.getenv("TYPHOON_BASE_URL", "https://api.opentyphoon.ai/v1").strip()
        or "https://api.opentyphoon.ai/v1",
        keep_pdf=_parse_bool(os.getenv("KEEP_PDF"), default=False),
        request_delay_min=delay_min,
        request_delay_max=delay_max,
        ocr_page_delay=max(0.0, _parse_float(os.getenv("OCR_PAGE_DELAY"), 3.2)),
        ocr_chunk_size=max(1, _parse_int(os.getenv("OCR_CHUNK_SIZE"), 50)),
        ocr_chunk_cooldown=max(0.0, _parse_float(os.getenv("OCR_CHUNK_COOLDOWN"), 15.0)),
        ocr_checkpoint_resume=_parse_bool(os.getenv("OCR_CHECKPOINT_RESUME"), default=True),
        ocr_split_output=_parse_bool(os.getenv("OCR_SPLIT_OUTPUT"), default=False),
        pdf_render_dpi=max(72, _parse_int(os.getenv("PDF_RENDER_DPI"), 200)),
        pdf_max_image_dim=max(600, _parse_int(os.getenv("PDF_MAX_IMAGE_DIM"), 1800)),
        request_timeout=max(5, _parse_int(os.getenv("REQUEST_TIMEOUT"), 30)),
        max_retries=max(1, _parse_int(os.getenv("MAX_RETRIES"), 3)),
        exclude_routine_notices=exclude_routine,
        exclude_keywords=custom_keywords,
        rclone_auto_sync=rclone_auto_sync,
        rclone_dest=rclone_dest,
        dry_run=dry_run,
        limit=limit,
        min_year_ce=min_year_ce,
        triage_file=resolved_triage_file,
        triage_tiers=resolved_tiers,
    )
