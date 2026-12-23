"""Post-OCR Google Drive upload helper using rclone (semi-auto mode for run.py)."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

DEFAULT_DRIVE_FOLDER = "gprocurement-ocr"


@dataclass
class RcloneSyncResult:
    attempted: bool
    succeeded: bool
    destination: str = ""
    message: str = ""


def find_rclone_binary() -> Optional[str]:
    """Locate the rclone binary in PATH or common Seedhost user-local folders."""
    found = shutil.which("rclone")
    if found:
        return found
    home = Path.home()
    for candidate in (
        home / "bin" / "rclone",
        home / ".local" / "bin" / "rclone",
        home / "rclone" / "rclone",
    ):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def list_rclone_remotes(rclone_bin: str) -> List[str]:
    """Return configured rclone remote names (e.g. ['gdrive:'])."""
    try:
        proc = subprocess.run(
            [rclone_bin, "listremotes"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("rclone listremotes failed: %s", exc)
        return []
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip().endswith(":")]


def resolve_rclone_destination(
    configured_dest: str,
    rclone_bin: str,
    default_folder: str = DEFAULT_DRIVE_FOLDER,
) -> Optional[str]:
    """Resolve target rclone destination (e.g. 'gdrive:gprocurement-ocr').

    If RCLONE_DEST is explicitly configured, use it as-is.
    Otherwise inspect configured remotes:
      - prefer 'gdrive:' if present
      - else if exactly 1 remote is configured, use '<remote><default_folder>'
      - else return None (ambiguous; user must set RCLONE_DEST in .env)
    """
    explicit = (configured_dest or "").strip()
    if explicit:
        return explicit

    remotes = list_rclone_remotes(rclone_bin)
    if not remotes:
        return None
    if "gdrive:" in remotes:
        return f"gdrive:{default_folder}"
    if len(remotes) == 1:
        return f"{remotes[0]}{default_folder}"
    return None


def sync_output_with_rclone(
    output_dir: Path,
    configured_dest: str = "",
) -> RcloneSyncResult:
    """Upload output/ markdown and index files to Google Drive via `rclone copy`.

    Uses `rclone copy` (never `sync` or `delete`) so existing files in Google Drive
    are always preserved.
    """
    if not output_dir.exists():
        return RcloneSyncResult(
            attempted=False,
            succeeded=True,
            message=f"Output directory not found ({output_dir}); skipped rclone.",
        )

    rclone_bin = find_rclone_binary()
    if not rclone_bin:
        return RcloneSyncResult(
            attempted=False,
            succeeded=False,
            message="rclone not found on this machine; skipped Google Drive sync.",
        )

    dest = resolve_rclone_destination(configured_dest, rclone_bin)
    if not dest:
        return RcloneSyncResult(
            attempted=False,
            succeeded=False,
            message=(
                "No unambiguous rclone remote found. Set RCLONE_DEST=<remote>:gprocurement-ocr "
                "in .env to enable automatic upload."
            ),
        )

    cmd = [
        rclone_bin,
        "copy",
        str(output_dir),
        dest,
        "--exclude",
        "*.tmp",
        "--exclude",
        "*.part",
        "--transfers",
        "4",
        "--checkers",
        "8",
        "--retries",
        "3",
        "--low-level-retries",
        "10",
    ]
    logger.info("Syncing %s -> %s via rclone copy ...", output_dir, dest)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except OSError as exc:
        msg = f"Failed to run rclone: {exc}"
        logger.error("%s", msg)
        return RcloneSyncResult(attempted=True, succeeded=False, destination=dest, message=msg)

    if proc.returncode == 0:
        msg = f"Uploaded output/ -> {dest}"
        logger.info("[RCLONE] %s", msg)
        return RcloneSyncResult(attempted=True, succeeded=True, destination=dest, message=msg)

    err_tail = (proc.stderr or proc.stdout or "").strip().splitlines()
    last_err = err_tail[-1] if err_tail else f"exit code {proc.returncode}"
    msg = f"rclone copy failed ({last_err})"
    logger.error("[RCLONE] %s", msg)
    return RcloneSyncResult(attempted=True, succeeded=False, destination=dest, message=msg)
