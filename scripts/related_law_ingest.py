#!/usr/bin/env python3
"""Related Law Acquisition & Safe Ingestion Pipeline (ทีมค้นหาและดาวน์โหลดกฎหมายที่เกี่ยวข้อง).

Safely acquires official Thai related laws (digital PDFs and clean HTML exports) into
`drive_cache/กฎหมายที่เกี่ยวข้อง/` AND uploads them to Google Drive
`gprocurement-ocr/กฎหมายที่เกี่ยวข้อง/` without duplicates.

Strict Safety & Policy Guards:
  1. Anti-Bot Compliance: Never bypasses HTTP 403/429/Cloudflare/CAPTCHA gates.
     Blocked URLs are recorded cleanly as `needs_user_pdf` in state/related_law_wishlist.yaml.
  2. OCR Policy Compliance: Never invokes tesseract-ocr. Digital PDFs are extracted via
     `pypdf` and checked for Thai text density (>= 80 Thai chars/page). Scanned image PDFs
     are flagged `needs_typhoon_ocr` for explicit Typhoon OCR approval.
  3. Strict 2-Folder Separation: Raw .md sources are uploaded ONLY to
     `gprocurement-ocr/กฎหมายที่เกี่ยวข้อง/` (never into `gprocurement-brain/`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from bs4 import BeautifulSoup
from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WISHLIST_PATH = PROJECT_ROOT / "state" / "related_law_wishlist.yaml"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "drive_cache" / "กฎหมายที่เกี่ยวข้อง"
DEFAULT_DRIVE_FOLDER_ID = "1Zzk87ZQgg5XYaj5JWB5K3lzLiEdbz9m7"

_HTTP_HEADERS = {
    "User-Agent": "curl/8.5.0",
    "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.8",
}
_MIN_THAI_CHARS_PER_PAGE = 80
_BOT_SIGNATURES = (
    "cf-browser-verification",
    "just a moment...",
    "attention required! | cloudflare",
    "g-recaptcha",
    "hcaptcha",
    "turnstile",
)


def _load_wishlist(path: Path) -> Dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _save_wishlist(path: Path, data: Dict[str, Any]) -> None:
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )


def _deterministic_uuid(slug: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"gprocurement-related-law:{slug}"))


def _count_thai(text: str) -> int:
    return sum(1 for ch in text if "\u0e00" <= ch <= "\u0e7f")


def _clean_whitespace(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    out: List[str] = []
    blank_run = 0
    for ln in lines:
        if not ln:
            blank_run += 1
            if blank_run <= 1:
                out.append("")
        else:
            blank_run = 0
            out.append(ln)
    return "\n".join(out).strip()


def _http_get(url: str, timeout: int = 30) -> Tuple[int, str, bytes]:
    req = urllib.request.Request(url, headers=_HTTP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ct = resp.headers.get("Content-Type", "")
            return resp.status, ct, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, "", b""


def _looks_like_bot_gate(html_text: str) -> bool:
    low = html_text[:6000].lower()
    return any(sig in low for sig in _BOT_SIGNATURES)


def _extract_html_to_markdown(html_bytes: bytes, title: str) -> Tuple[str, int]:
    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        tag.decompose()

    root = soup.find("article") or soup.find(id="main") or soup.find("body") or soup
    chunks: List[str] = []
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "tr", "div"], recursive=True):
        # Skip container divs that hold block children to avoid duplication
        if el.name == "div" and el.find(["p", "h1", "h2", "h3", "h4", "div", "table", "ul", "ol"]):
            continue
        txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
        if not txt:
            continue
        if el.name == "h1":
            chunks.append(f"## {txt}")
        elif el.name in {"h2", "h3"}:
            chunks.append(f"### {txt}")
        elif el.name == "h4":
            chunks.append(f"#### {txt}")
        elif el.name == "li":
            chunks.append(f"- {txt}")
        else:
            chunks.append(txt)

    # Deduplicate consecutive identical lines
    deduped: List[str] = []
    for c in chunks:
        if not deduped or deduped[-1] != c:
            deduped.append(c)
    body = _clean_whitespace("\n\n".join(deduped))
    approx_pages = max(1, round(len(body) / 2200))
    return body, approx_pages


def _extract_digital_pdf_to_markdown(pdf_bytes: bytes) -> Tuple[str, int, float]:
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        tf.write(pdf_bytes)
        tmp_path = Path(tf.name)
    try:
        reader = PdfReader(str(tmp_path))
        page_texts: List[str] = []
        total_thai = 0
        for idx, page in enumerate(reader.pages, 1):
            raw = page.extract_text() or ""
            cleaned = _clean_whitespace(raw)
            total_thai += _count_thai(cleaned)
            if cleaned:
                page_texts.append(f"<!-- Page {idx} / {len(reader.pages)} -->\n\n{cleaned}")
        pages = max(1, len(reader.pages))
        thai_per_page = total_thai / pages
        return "\n\n---\n\n".join(page_texts), pages, thai_per_page
    finally:
        tmp_path.unlink(missing_ok=True)


def _resolve_ocs_pdf_url(item_url: str) -> Optional[str]:
    status, ct, data = _http_get(item_url)
    if status != 200 or not data:
        return None
    html = data.decode("utf-8", errors="ignore")
    if _looks_like_bot_gate(html):
        return None
    m = re.search(r'href="([^"]*(?:power_link/download|indexs/download)[^"]*)"', html, re.I)
    if not m:
        return None
    return urllib.parse.urljoin(item_url, m.group(1))


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _upload_to_drive(local_path: Path, folder_id: str) -> str:
    """Upload or update-in-place into Google Drive gprocurement-ocr/กฎหมายที่เกี่ยวข้อง/."""
    ls_res = subprocess.run(
        ["gdrive", "readonly", "ls", folder_id, "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    items = json.loads(ls_res.stdout) if ls_res.stdout.strip() else []
    existing = next((it for it in items if it.get("name") == local_path.name and not it.get("trashed")), None)
    if existing:
        if (existing.get("md5Checksum") or "").lower() == _md5_file(local_path):
            return existing["id"]
        subprocess.run(
            ["gdrive", "mutate", "update", existing["id"], str(local_path), "--mime-type", "text/markdown"],
            capture_output=True,
            text=True,
            check=True,
        )
        return existing["id"]

    up_res = subprocess.run(
        ["gdrive", "mutate", "upload", str(local_path), "--parent", folder_id, "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    meta = json.loads(up_res.stdout) if up_res.stdout.strip() else {}
    return str(meta.get("id") or "")


def _write_related_law_md(
    entry: Dict[str, Any],
    body_md: str,
    pages: int,
    extract_method: str,
    resolved_url: str,
    output_dir: Path,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = entry["slug"]
    uid = _deterministic_uuid(slug)
    short8 = uid.replace("-", "")[:8]
    safe_title = re.sub(r"[^\u0e00-\u0e7fa-zA-Z0-9._-]+", "_", entry["title"]).strip("_")[:52]
    filename = f"{safe_title}_{short8}.md"
    out_path = output_dir / filename

    title_esc = str(entry["title"]).replace('"', '\\"')
    doc_no_esc = str(entry.get("doc_no") or "").replace('"', '\\"')
    frontmatter = "\n".join(
        [
            "---",
            f'uuid: "{uid}"',
            'category: "กฎหมายที่เกี่ยวข้อง"',
            f'title: "{title_esc}"',
            f'doc_no: "{doc_no_esc}"',
            f'doc_date: "{entry.get("doc_date", "")}"',
            f'source_filename: "{slug}.md"',
            f'source_url: "{resolved_url}"',
            f"pages: {pages}",
            f'ocr_model: "{extract_method}"',
            "---",
            "",
            f"# {entry['title']}",
            "",
            f"> แหล่งข้อมูลต้นฉบับ: [{resolved_url}]({resolved_url}) — หมวดกฎหมายที่เกี่ยวข้องกับการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ",
            "",
            body_md,
            "",
        ]
    )
    out_path.write_text(frontmatter, encoding="utf-8")
    return out_path


def _process_entry(
    entry: Dict[str, Any],
    output_dir: Path,
    drive_folder_id: str,
    upload_drive: bool,
    local_pdf: Optional[Path] = None,
) -> Tuple[str, str]:
    slug = entry["slug"]
    source_type = entry.get("source_type", "pdf_url")
    source_url = entry.get("source_url", "")
    resolved_url = source_url

    if local_pdf is not None:
        pdf_bytes = local_pdf.read_bytes()
        body_md, pages, thai_pp = _extract_digital_pdf_to_markdown(pdf_bytes)
        if thai_pp < _MIN_THAI_CHARS_PER_PAGE or _count_thai(body_md) < 300:
            entry["status"] = "needs_typhoon_ocr"
            return "needs_typhoon_ocr", f"Scanned PDF detected ({thai_pp:.1f} Thai chars/page) — use Typhoon OCR"
        extract_method = "digital-pdf-pypdf"
        resolved_url = source_url or str(local_pdf.name)
    elif source_type == "html_export":
        status, ct, data = _http_get(source_url)
        if status != 200 or not data:
            entry["status"] = "needs_user_pdf"
            return "needs_user_pdf", f"HTTP {status} from {source_url}"
        html_txt = data.decode("utf-8", errors="ignore")
        if _looks_like_bot_gate(html_txt):
            entry["status"] = "needs_user_pdf"
            return "needs_user_pdf", f"Anti-bot/WAF gate detected at {source_url}"
        body_md, pages = _extract_html_to_markdown(data, entry["title"])
        if _count_thai(body_md) < 400:
            entry["status"] = "needs_user_pdf"
            return "needs_user_pdf", f"Insufficient Thai text extracted ({_count_thai(body_md)} chars)"
        extract_method = "digital-html-extract"
    elif source_type in {"pdf_url", "ocs_item"}:
        pdf_url = source_url
        if source_type == "ocs_item":
            pdf_url = _resolve_ocs_pdf_url(source_url) or ""
            if not pdf_url:
                entry["status"] = "needs_user_pdf"
                return "needs_user_pdf", f"No direct downloadable PDF found on Krisdika item {source_url}"
            resolved_url = pdf_url
        status, ct, data = _http_get(pdf_url, timeout=45)
        if status != 200 or not data or not data[:5].startswith(b"%PDF"):
            entry["status"] = "needs_user_pdf"
            return "needs_user_pdf", f"Non-PDF or HTTP {status} from {pdf_url}"
        body_md, pages, thai_pp = _extract_digital_pdf_to_markdown(data)
        if thai_pp < _MIN_THAI_CHARS_PER_PAGE or _count_thai(body_md) < 300:
            entry["status"] = "needs_typhoon_ocr"
            return "needs_typhoon_ocr", f"Scanned PDF ({thai_pp:.1f} Thai chars/page) — needs Typhoon OCR"
        extract_method = "digital-pdf-pypdf"
    else:
        return "skipped", f"Unsupported source_type: {source_type}"

    out_path = _write_related_law_md(
        entry=entry,
        body_md=body_md,
        pages=pages,
        extract_method=extract_method,
        resolved_url=resolved_url,
        output_dir=output_dir,
    )
    entry["local_file"] = str(out_path.relative_to(PROJECT_ROOT))
    entry["pages"] = pages
    entry["thai_chars"] = _count_thai(body_md)

    if upload_drive:
        drive_id = _upload_to_drive(out_path, drive_folder_id)
        if drive_id:
            entry["drive_file_id"] = drive_id

    entry["status"] = "installed"
    return "installed", f"{out_path.name} ({pages} pages, {entry['thai_chars']:,} Thai chars)"


def cmd_status(wishlist_path: Path) -> int:
    wl = _load_wishlist(wishlist_path)
    laws = wl.get("laws") or []
    print(f"Related Law Wishlist ({len(laws)} entries):")
    for item in laws:
        st = item.get("status", "queued")
        p = item.get("priority", 2)
        print(f"  [P{p}] [{st:17s}] {item['slug']:32s} | {item['title']}")
    return 0


def cmd_fetch(
    wishlist_path: Path,
    output_dir: Path,
    slug: Optional[str],
    all_queued: bool,
    limit: Optional[int],
    upload_drive: bool,
) -> int:
    wl = _load_wishlist(wishlist_path)
    drive_folder_id = str(wl.get("drive_related_folder_id") or DEFAULT_DRIVE_FOLDER_ID)
    laws = wl.get("laws") or []

    targets = []
    for item in laws:
        if slug and item.get("slug") == slug:
            targets.append(item)
        elif all_queued and item.get("status") == "queued":
            targets.append(item)
    if limit is not None:
        targets = targets[:limit]

    if not targets:
        print("No matching target laws to fetch.")
        return 0

    ok_cnt = 0
    fail_cnt = 0
    for item in targets:
        st, msg = _process_entry(item, output_dir, drive_folder_id, upload_drive=upload_drive)
        print(f"  [{st.upper():17s}] {item['slug']:32s} -> {msg}")
        if st == "installed":
            ok_cnt += 1
        else:
            fail_cnt += 1

    _save_wishlist(wishlist_path, wl)
    print(f"FETCH_SUMMARY: installed={ok_cnt}, needs_action={fail_cnt}")
    return 0


def cmd_ingest_local(
    wishlist_path: Path,
    output_dir: Path,
    slug: str,
    local_pdf: Path,
    upload_drive: bool,
) -> int:
    wl = _load_wishlist(wishlist_path)
    drive_folder_id = str(wl.get("drive_related_folder_id") or DEFAULT_DRIVE_FOLDER_ID)
    item = next((x for x in (wl.get("laws") or []) if x.get("slug") == slug), None)
    if item is None:
        print(f"ERROR: Unknown slug '{slug}' in {wishlist_path}", file=sys.stderr)
        return 1
    st, msg = _process_entry(item, output_dir, drive_folder_id, upload_drive=upload_drive, local_pdf=local_pdf)
    _save_wishlist(wishlist_path, wl)
    print(f"[{st.upper()}] {slug} -> {msg}")
    return 0 if st == "installed" else 2


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Related Law Acquisition & Safe Ingestion CLI.")
    parser.add_argument("--wishlist", type=Path, default=WISHLIST_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Show related-law wishlist status")

    p_fetch = sub.add_parser("fetch", help="Download & ingest queued related laws from official sources")
    p_fetch.add_argument("--id", dest="slug", type=str, default=None, help="Fetch a single slug")
    p_fetch.add_argument("--all-queued", action="store_true", help="Fetch all queued entries")
    p_fetch.add_argument("--limit", type=int, default=None, help="Max laws to fetch in this run")
    p_fetch.add_argument("--no-drive", action="store_true", help="Skip uploading to Google Drive")

    p_loc = sub.add_parser("ingest-local", help="Ingest a user-uploaded digital PDF for a wishlist slug")
    p_loc.add_argument("local_pdf", type=Path)
    p_loc.add_argument("--id", dest="slug", required=True)
    p_loc.add_argument("--no-drive", action="store_true")

    args = parser.parse_args(argv)
    if args.cmd == "status":
        return cmd_status(args.wishlist)
    if args.cmd == "fetch":
        return cmd_fetch(
            wishlist_path=args.wishlist,
            output_dir=args.output_dir,
            slug=args.slug,
            all_queued=args.all_queued,
            limit=args.limit,
            upload_drive=not args.no_drive,
        )
    if args.cmd == "ingest-local":
        return cmd_ingest_local(
            wishlist_path=args.wishlist,
            output_dir=args.output_dir,
            slug=args.slug,
            local_pdf=args.local_pdf,
            upload_drive=not args.no_drive,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
