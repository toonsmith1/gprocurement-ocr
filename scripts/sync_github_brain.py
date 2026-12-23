#!/usr/bin/env python3
"""Sync local Obsidian vault/ (including index.html Web Brain X-Ray) to GitHub repo toonsmith1/gprocurement-brain.

Cleanly mirrors vault/ onto the separate public brain repository so users can:
  1. Browse the live Interactive Brain X-Ray Scanner via GitHub Pages (zero installs!)
  2. Open the vault in Obsidian via `git pull` / Obsidian Git / Download ZIP (no Google Drive for Desktop!)
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BRAIN_REPO = "https://github.com/toonsmith1/gprocurement-brain.git"


def _run(cmd: List[str], cwd: Path) -> str:
    res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=True)
    return res.stdout.strip()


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


def push_vault_to_github(vault_dir: Path, repo_url: str, branch: str, message: Optional[str]) -> int:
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
    args = parser.parse_args(argv)
    return push_vault_to_github(args.vault_dir, args.repo, args.branch, args.message)


if __name__ == "__main__":
    sys.exit(main())
