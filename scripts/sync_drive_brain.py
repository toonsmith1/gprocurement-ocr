#!/usr/bin/env python3
"""Two-folder Google Drive sync helper for gprocurement-ocr <-> gprocurement-brain.

Strict one-way folder separation (zero risk of rclone/sync collisions):
  - `pull`: Reads ONLY from Google Drive folder `gprocurement-ocr/` (raw OCR .md from Seedhost)
            into local `output/<category>/`, skipping unchanged files via MD5 checksum.
  - `push`: Writes local `vault/` into separate top-level Google Drive folder `gprocurement-brain/`,
            creating subfolders once and updating changed files in-place (zero duplicates).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FOLDER_MIME = "application/vnd.google-apps.folder"
DEFAULT_SOURCE_FOLDER = "gprocurement-ocr"
DEFAULT_BRAIN_FOLDER = "gprocurement-brain"


def _gdrive(*args: str) -> str:
    res = subprocess.run(["gdrive", *args], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _find_top_level_folder(name: str) -> Optional[Dict[str, Any]]:
    raw = _gdrive("readonly", "search", "--name-exact", name, "--json")
    items = json.loads(raw) if raw else []
    folders = [it for it in items if it.get("mimeType") == FOLDER_MIME and not it.get("trashed")]
    return folders[0] if folders else None


def _ls_folder(folder_id: str) -> List[Dict[str, Any]]:
    raw = _gdrive("readonly", "ls", folder_id, "--json")
    return json.loads(raw) if raw else []


def _ensure_child_folder(parent_id: str, name: str, existing_children: Dict[str, Dict[str, Any]]) -> str:
    if name in existing_children and existing_children[name].get("mimeType") == FOLDER_MIME:
        return existing_children[name]["id"]
    _gdrive("mutate", "mkdir", name, "--parent", parent_id)
    for item in _ls_folder(parent_id):
        if item.get("name") == name and item.get("mimeType") == FOLDER_MIME:
            existing_children[name] = item
            return item["id"]
    raise RuntimeError(f"Failed to locate newly created Drive folder '{name}' under {parent_id}")


def pull_from_drive(source_folder_name: str, output_dir: Path) -> int:
    folder = _find_top_level_folder(source_folder_name)
    if not folder:
        print(f"ERROR: Google Drive folder '{source_folder_name}' not found.", file=sys.stderr)
        return 1

    root_id = folder["id"]
    output_dir.mkdir(parents=True, exist_ok=True)
    top_items = _ls_folder(root_id)

    downloaded = 0
    skipped = 0
    categories = 0

    for item in sorted(top_items, key=lambda x: x.get("name", "")):
        name = item.get("name", "")
        if item.get("mimeType") == FOLDER_MIME:
            # Skip any accidental brain/docs folders inside source
            if name in {DEFAULT_BRAIN_FOLDER, "Neuro_Brain", "docs", ".obsidian"}:
                continue
            categories += 1
            cat_dir = output_dir / name
            cat_dir.mkdir(parents=True, exist_ok=True)
            children = _ls_folder(item["id"])
            cat_dl = 0
            cat_skip = 0
            for f in sorted(children, key=lambda x: x.get("name", "")):
                fname = f.get("name", "")
                if f.get("mimeType") == FOLDER_MIME or not fname.endswith(".md"):
                    continue
                dest = cat_dir / fname
                remote_md5 = (f.get("md5Checksum") or "").lower()
                if dest.exists() and remote_md5 and _md5_file(dest) == remote_md5:
                    skipped += 1
                    cat_skip += 1
                    continue
                _gdrive("readonly", "download", f["id"], "--out", str(dest))
                downloaded += 1
                cat_dl += 1
            print(f"  [pull] {name}/ : downloaded={cat_dl}, unchanged={cat_skip}")
        elif name == "CANCELLED_INDEX.md":
            dest = output_dir / "CANCELLED_INDEX.md"
            remote_md5 = (item.get("md5Checksum") or "").lower()
            if not (dest.exists() and remote_md5 and _md5_file(dest) == remote_md5):
                _gdrive("readonly", "download", item["id"], "--out", str(dest))
                downloaded += 1
            else:
                skipped += 1

    print(f"PULL COMPLETE: categories={categories}, downloaded={downloaded}, unchanged={skipped}")
    return 0


def _mime_for_file(path: Path) -> str:
    suf = path.suffix.lower()
    if suf == ".md":
        return "text/markdown"
    if suf == ".json":
        return "application/json"
    if suf == ".css":
        return "text/css"
    if suf == ".pdf":
        return "application/pdf"
    return "text/plain"


def _sync_dir_to_drive(
    local_dir: Path,
    drive_folder_id: str,
    stats: Dict[str, int],
    *,
    in_obsidian: bool = False,
    force_obsidian_config: bool = False,
) -> None:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    children_list = _ls_folder(drive_folder_id)
    children_by_name: Dict[str, Dict[str, Any]] = {
        c["name"]: c for c in children_list if not c.get("trashed")
    }

    subdirs: List[Path] = []
    file_jobs: List[Tuple[Path, Optional[Dict[str, Any]]]] = []

    for entry in sorted(local_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name)):
        if entry.name.endswith(".tmp") or entry.name == ".DS_Store":
            continue
        if entry.is_dir():
            subdirs.append(entry)
        elif entry.is_file():
            existing = children_by_name.get(entry.name)
            if existing and existing.get("mimeType") != FOLDER_MIME:
                # Never overwrite user's live Obsidian workspace/config once created on Drive
                if in_obsidian and not force_obsidian_config:
                    stats["unchanged"] += 1
                    continue
                remote_md5 = (existing.get("md5Checksum") or "").lower()
                if remote_md5 and remote_md5 == _md5_file(entry):
                    stats["unchanged"] += 1
                    continue
            file_jobs.append((entry, existing))

    def _upload_one(entry: Path, existing: Optional[Dict[str, Any]]) -> str:
        mime = _mime_for_file(entry)
        if existing and existing.get("mimeType") != FOLDER_MIME:
            _gdrive("mutate", "update", existing["id"], str(entry), "--mime-type", mime)
            return "updated"
        _gdrive("mutate", "upload", str(entry), "--parent", drive_folder_id, "--mime-type", mime)
        return "uploaded"

    if file_jobs:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(_upload_one, e, ex) for e, ex in file_jobs]
            for fut in as_completed(futs):
                stats[fut.result()] += 1

    for sub in subdirs:
        sub_id = _ensure_child_folder(drive_folder_id, sub.name, children_by_name)
        _sync_dir_to_drive(
            sub,
            sub_id,
            stats,
            in_obsidian=in_obsidian or (sub.name == ".obsidian"),
            force_obsidian_config=force_obsidian_config,
        )


def push_to_drive(
    brain_folder_name: str,
    vault_dir: Path,
    *,
    force_obsidian_config: bool = False,
) -> int:
    if not vault_dir.exists():
        print(f"ERROR: Vault directory not found: {vault_dir}", file=sys.stderr)
        return 1

    folder = _find_top_level_folder(brain_folder_name)
    if not folder:
        _gdrive("mutate", "mkdir", brain_folder_name)
        folder = _find_top_level_folder(brain_folder_name)
    if not folder:
        print(f"ERROR: Could not create/find Drive folder '{brain_folder_name}'.", file=sys.stderr)
        return 1

    root_id = folder["id"]
    root_url = folder.get("webViewLink") or f"https://drive.google.com/drive/folders/{root_id}"
    stats = {"uploaded": 0, "updated": 0, "unchanged": 0}
    _sync_dir_to_drive(vault_dir, root_id, stats, force_obsidian_config=force_obsidian_config)

    print(
        f"PUSH COMPLETE -> {brain_folder_name}/ ({root_id}): "
        f"uploaded={stats['uploaded']}, updated={stats['updated']}, unchanged={stats['unchanged']}"
    )
    print(f"BRAIN_FOLDER_URL: {root_url}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Sync raw OCR from gprocurement-ocr/ and push vault to gprocurement-brain/.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pull = sub.add_parser("pull", help="Pull raw OCR .md files from Drive gprocurement-ocr/ into local output/")
    p_pull.add_argument("--source-folder", default=DEFAULT_SOURCE_FOLDER)
    p_pull.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "output")

    p_push = sub.add_parser("push", help="Push local vault/ into separate Drive folder gprocurement-brain/")
    p_push.add_argument("--brain-folder", default=DEFAULT_BRAIN_FOLDER)
    p_push.add_argument("--vault-dir", type=Path, default=PROJECT_ROOT / "vault")
    p_push.add_argument(
        "--force-obsidian-config",
        action="store_true",
        help="Also overwrite existing .obsidian/ config files on Drive (default: create-if-missing only).",
    )

    args = parser.parse_args(argv)
    if args.cmd == "pull":
        return pull_from_drive(args.source_folder, args.output_dir)
    return push_to_drive(
        args.brain_folder,
        args.vault_dir,
        force_obsidian_config=args.force_obsidian_config,
    )


if __name__ == "__main__":
    sys.exit(main())
