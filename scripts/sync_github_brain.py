#!/usr/bin/env python3
"""Sync local Obsidian vault/ (including index.html Web Brain X-Ray) to GitHub repo toonsmith1/gprocurement-brain.

Cleanly mirrors vault/ onto the separate public brain repository so users can:
  1. Browse the live Interactive Brain X-Ray Scanner via GitHub Pages (zero installs!)
  2. Open the vault in Obsidian via `git pull` / Obsidian Git / Download ZIP (no Google Drive for Desktop!)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BRAIN_REPO = "https://github.com/toonsmith1/gprocurement-brain.git"


def _run(cmd: List[str], cwd: Path) -> str:
    res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    if res.returncode != 0:
        print(f"Command {' '.join(cmd)} failed in {cwd}:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}", file=sys.stderr)
        raise subprocess.CalledProcessError(res.returncode, cmd, output=res.stdout, stderr=res.stderr)
    return res.stdout.strip()


def _read_graph_summary(root_dir: Path) -> Tuple[int, Set[str]]:
    """Return (node_count, set_of_doc_types) from 99_System/neuro_graph.json if present."""
    graph_path = root_dir / "99_System" / "neuro_graph.json"
    if not graph_path.exists():
        return 0, set()
    try:
        data = json.loads(graph_path.read_text(encoding="utf-8"))
        nodes = data.get("nodes") or {}
        if not isinstance(nodes, dict):
            return 0, set()
        types = {
            str(v.get("doc_type") or "").strip()
            for v in nodes.values()
            if isinstance(v, dict) and v.get("doc_type")
        }
        return len(nodes), types
    except (OSError, json.JSONDecodeError):
        return 0, set()


def _check_anti_shrink_guard(vault_dir: Path, repo_dir: Path, force_shrink: bool) -> Optional[str]:
    """Prevent a stale local cache from accidentally overwriting a larger live Brain."""
    if force_shrink:
        return None
    remote_count, remote_types = _read_graph_summary(repo_dir)
    if remote_count == 0:
        return None
    local_count, local_types = _read_graph_summary(vault_dir)
    missing_types = sorted(remote_types - local_types)
    if local_count < remote_count - 2 or missing_types:
        detail = f"local={local_count} vs remote={remote_count}"
        if missing_types:
            detail += f", missing doc_types={missing_types}"
        return (
            f"SAFETY GUARD ABORTED PUSH ({detail})! "
            "Your local drive_cache/ or git repo looks stale and would wipe live Brain nodes. "
            "Run `git pull --rebase origin main && python scripts/sync_drive_brain.py pull "
            "--source-folder gprocurement-ocr --output-dir drive_cache && python build_brain.py "
            "--no-ai --output-dir drive_cache` first (or pass --force-shrink if intentional)."
        )
    return None


def _mirror_vault(vault_dir: Path, repo_dir: Path) -> None:
    """Mirror vault_dir into repo_dir while keeping repo_dir/.git untouched."""
    for entry in list(repo_dir.iterdir()):
        if entry.name == ".git":
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()

    for entry in vault_dir.iterdir():
        if entry.name.endswith(".tmp") or entry.name in {".DS_Store", ".drive_sync_manifest.json"}:
            continue
        dest = repo_dir / entry.name
        if entry.is_dir():
            shutil.copytree(entry, dest)
        else:
            shutil.copy2(entry, dest)


def push_vault_to_github(
    vault_dir: Path,
    repo_url: str,
    branch: str,
    message: Optional[str],
    *,
    force_shrink: bool = False,
) -> int:
    if not vault_dir.exists():
        print(f"ERROR: Vault directory not found: {vault_dir}", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as td:
        repo_dir = Path(td) / "brain_repo"
        cloned = False
        try:
            _run(["git", "clone", "--depth", "1", "--branch", branch, repo_url, str(repo_dir)], cwd=Path(td))
            cloned = True
        except subprocess.CalledProcessError:
            # Empty newly created repo: initialize main branch cleanly
            repo_dir.mkdir(parents=True, exist_ok=True)
            _run(["git", "init", "-b", branch], cwd=repo_dir)
            _run(["git", "remote", "add", "origin", repo_url], cwd=repo_dir)

        if cloned:
            guard_err = _check_anti_shrink_guard(vault_dir, repo_dir, force_shrink=force_shrink)
            if guard_err:
                print(f"ERROR: {guard_err}", file=sys.stderr)
                return 2

        _mirror_vault(vault_dir, repo_dir)

        # Ensure git identity is set in this temp clone
        _run(["git", "config", "user.name", "gprocurement-brain-bot"], cwd=repo_dir)
        _run(["git", "config", "user.email", "toonsmith1@users.noreply.github.com"], cwd=repo_dir)

        _run(["git", "add", "-A"], cwd=repo_dir)
        status = _run(["git", "status", "--porcelain"], cwd=repo_dir)
        if not status:
            print("GITHUB BRAIN SYNC: No changes to push (already up to date).")
            return 0

        date_str = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
        commit_msg = message or f"chore(brain): sync Obsidian vault & Web X-Ray ({date_str})"
        _run(["git", "commit", "-m", commit_msg], cwd=repo_dir)
        _run(["git", "push", "-u", "origin", branch], cwd=repo_dir)
        rev = _run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir)
        mode = "updated" if cloned else "initialized"
        print(f"GITHUB BRAIN SYNC COMPLETE ({mode}): {repo_url} @ {branch} ({rev})")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Push local vault/ to separate GitHub brain repository.")
    parser.add_argument("--vault-dir", type=Path, default=PROJECT_ROOT / "vault")
    parser.add_argument("--repo", default=DEFAULT_BRAIN_REPO)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--message", default=None)
    parser.add_argument(
        "--force-shrink",
        action="store_true",
        help="Allow pushing a vault with fewer neurons or fewer doc_types than the live GitHub Brain.",
    )
    args = parser.parse_args(argv)
    return push_vault_to_github(
        args.vault_dir,
        args.repo,
        args.branch,
        args.message,
        force_shrink=args.force_shrink,
    )


if __name__ == "__main__":
    sys.exit(main())
