"""PDF-to-image rendering (pypdfium2, no poppler) and chunked Typhoon OCR pipeline.

Designed for large government manuals (100-300+ pages):
- Renders 1 page at a time to PNG via pypdfium2 (never sends a >50-page PDF upload)
- Processes pages in configurable chunks (default 50 pages/chunk) with cooldown pauses
  between chunks and reopens PDFium per chunk to keep RAM low on Seedhost
- Saves per-page checkpoints atomically so interrupted runs resume without re-OCRing
- Supports merging into 1 Markdown file (default) or splitting output by chunk
"""

from __future__ import annotations

import logging
import math
import os
import re
import shutil
import tempfile
import time
import unicodedata
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import pypdfium2 as pdfium

from .crawler import DocumentItem

logger = logging.getLogger(__name__)


@dataclass
class OcrResult:
    markdown: str
    pages: int
    page_markdowns: List[str] = field(default_factory=list)
    resumed_pages: int = 0
    chunks_total: int = 1


def _truncate_utf8_bytes(text: str, max_bytes: int) -> str:
    """Truncate text so its UTF-8 encoding never exceeds max_bytes without splitting codepoints."""
    out: List[str] = []
    used = 0
    for ch in text:
        ch_bytes = len(ch.encode("utf-8"))
        if used + ch_bytes > max_bytes:
            break
        out.append(ch)
        used += ch_bytes
    return "".join(out)


def sanitize_stem(name: str, uuid: str, max_bytes: int = 160) -> str:
    """Create a collision-free, filesystem-safe filename stem ending with short UUID.

    Enforces UTF-8 byte length (not just character count) because Thai characters
    use 3 bytes each in UTF-8 and Linux filesystems limit filenames to 255 bytes.
    Leaving headroom below 255 bytes guarantees space for short UUID, part suffix
    (_part01_p001-050), and atomic .md.tmp suffix.
    """
    text = unicodedata.normalize("NFC", name or "").strip()
    text = re.sub(r"[\\/:*?\"<>|\r\n\t]+", "_", text)
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"_+", "_", text).strip("._-")
    if not text:
        text = "document"
    if len(text.encode("utf-8")) > max_bytes:
        text = _truncate_utf8_bytes(text, max_bytes).rstrip("._-")
        if not text:
            text = "document"
    short_id = uuid.replace("-", "")[:8]
    return f"{text}_{short_id}"


def sanitize_filename(name: str, uuid: str, max_bytes: int = 160) -> str:
    """Create a collision-free, filesystem-safe .md filename ending with short UUID."""
    return f"{sanitize_stem(name, uuid, max_bytes=max_bytes)}.md"


def render_pdf_page_to_png(
    pdf_doc: pdfium.PdfDocument,
    page_index: int,
    out_png_path: Path,
    *,
    dpi: int = 200,
    max_image_dim: int = 1800,
) -> Path:
    """Render a single PDF page to PNG using pypdfium2 (zero poppler dependency)."""
    page = pdf_doc[page_index]
    try:
        width_pt, height_pt = page.get_size()
        longest_pt = max(width_pt, height_pt, 1.0)
        scale = dpi / 72.0
        if longest_pt * scale > max_image_dim:
            scale = max_image_dim / longest_pt

        bitmap = page.render(scale=scale)
        try:
            pil_image = bitmap.to_pil()
            pil_image.save(out_png_path, format="PNG", optimize=True)
            pil_image.close()
        finally:
            bitmap.close()
    finally:
        page.close()
    return out_png_path


def _import_typhoon_ocr_document() -> Callable[..., str]:
    """Import typhoon_ocr.ocr_document while suppressing its poppler ImportWarning.

    Because we render PDFs to PNG via pypdfium2 and pass image paths to ocr_document,
    Poppler binaries (pdfinfo/pdftoppm) are never invoked.
    """
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=ImportWarning, module=r"typhoon_ocr.*")
        from typhoon_ocr import ocr_document  # type: ignore

    return ocr_document


def _yaml_escape(value: str) -> str:
    cleaned = (value or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{cleaned}"'


def build_document_markdown(
    item: DocumentItem,
    page_markdowns: List[str],
    *,
    ocr_model: str,
    start_page: int = 1,
    total_doc_pages: Optional[int] = None,
    part_info: Optional[Tuple[int, int]] = None,
) -> str:
    """Assemble YAML frontmatter + per-page OCR outputs into one Markdown document."""
    processed_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    chunk_len = len(page_markdowns)
    total_pages = total_doc_pages if total_doc_pages is not None else chunk_len
    end_page = start_page + chunk_len - 1

    header_lines = [
        "---",
        f"title: {_yaml_escape(item.title)}",
        f"category: {_yaml_escape(item.category)}",
        f"uuid: {_yaml_escape(item.uuid)}",
        f"doc_no: {_yaml_escape(item.doc_no)}",
        f"doc_date: {_yaml_escape(item.doc_date)}",
        f"topic: {_yaml_escape(item.topic)}",
        f"source_filename: {_yaml_escape(item.filename)}",
        f"source_url: {_yaml_escape(item.pdf_url)}",
        f"pages: {total_pages}",
    ]
    if part_info is not None:
        part_idx, total_parts = part_info
        header_lines.append(f"part: {part_idx}")
        header_lines.append(f"total_parts: {total_parts}")
        header_lines.append(f'page_range: "{start_page}-{end_page}"')
    header_lines.extend(
        [
            f"ocr_model: {_yaml_escape(ocr_model)}",
            f"processed_at: {_yaml_escape(processed_at)}",
            "---",
            "",
        ]
    )

    if part_info is not None:
        part_idx, total_parts = part_info
        header_lines.append(
            f"# {item.title} (Part {part_idx}/{total_parts}: หน้า {start_page}-{end_page})"
        )
    else:
        header_lines.append(f"# {item.title}")
    header_lines.append("")

    body_parts: List[str] = []
    for offset, content in enumerate(page_markdowns):
        page_num = start_page + offset
        cleaned = (content or "").strip()
        if total_pages > 1:
            body_parts.append(f"<!-- Page {page_num} / {total_pages} -->\n\n{cleaned}")
        else:
            body_parts.append(cleaned)

    separator = "\n\n---\n\n"
    return "\n".join(header_lines) + separator.join(body_parts).strip() + "\n"


def write_markdown_atomic(output_path: Path, content: str) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, output_path)


def save_ocr_outputs(
    item: DocumentItem,
    ocr_result: OcrResult,
    output_category_dir: Path,
    *,
    ocr_model: str,
    split_output: bool = False,
    chunk_size: int = 50,
) -> List[Path]:
    """Write either a single merged .md file or chunk-split part files + index .md."""
    stem = sanitize_stem(item.title, item.uuid)
    if not split_output or ocr_result.pages <= chunk_size:
        single_path = output_category_dir / f"{stem}.md"
        write_markdown_atomic(single_path, ocr_result.markdown)
        return [single_path]

    total_pages = ocr_result.pages
    total_parts = math.ceil(total_pages / chunk_size)
    written_paths: List[Path] = []
    part_links: List[str] = []

    for part_idx in range(1, total_parts + 1):
        start_idx = (part_idx - 1) * chunk_size
        end_idx = min(start_idx + chunk_size, total_pages)
        start_page = start_idx + 1
        end_page = end_idx

        part_filename = f"{stem}_part{part_idx:02d}_p{start_page:03d}-{end_page:03d}.md"
        part_path = output_category_dir / part_filename
        part_md = build_document_markdown(
            item,
            ocr_result.page_markdowns[start_idx:end_idx],
            ocr_model=ocr_model,
            start_page=start_page,
            total_doc_pages=total_pages,
            part_info=(part_idx, total_parts),
        )
        write_markdown_atomic(part_path, part_md)
        written_paths.append(part_path)
        part_links.append(f"- [Part {part_idx}/{total_parts} (หน้า {start_page}–{end_page})](./{part_filename})")

    # Write a lightweight index file linking all parts
    index_path = output_category_dir / f"{stem}.md"
    index_lines = [
        "---",
        f"title: {_yaml_escape(item.title)}",
        f"category: {_yaml_escape(item.category)}",
        f"uuid: {_yaml_escape(item.uuid)}",
        f"doc_date: {_yaml_escape(item.doc_date)}",
        f"source_url: {_yaml_escape(item.pdf_url)}",
        f"pages: {total_pages}",
        f"parts: {total_parts}",
        f"ocr_model: {_yaml_escape(ocr_model)}",
        "---",
        "",
        f"# {item.title}",
        "",
        f"เอกสารนี้มีทั้งหมด **{total_pages} หน้า** แบ่งเป็น **{total_parts} ส่วน** (ส่วนละไม่เกิน {chunk_size} หน้า):",
        "",
        *part_links,
        "",
    ]
    write_markdown_atomic(index_path, "\n".join(index_lines))
    return [index_path, *written_paths]


class TyphoonOcrProcessor:
    """Chunked, resumable page-by-page PDF OCR processor (pypdfium2 + Typhoon OCR API)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "typhoon-ocr",
        base_url: str = "https://api.opentyphoon.ai/v1",
        dpi: int = 200,
        max_image_dim: int = 1800,
        page_delay: float = 3.2,
        chunk_size: int = 50,
        chunk_cooldown: float = 15.0,
        checkpoint_dir: Optional[Path] = None,
        checkpoint_resume: bool = True,
        max_retries: int = 3,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.dpi = dpi
        self.max_image_dim = max_image_dim
        self.page_delay = page_delay
        self.chunk_size = max(1, chunk_size)
        self.chunk_cooldown = max(0.0, chunk_cooldown)
        self.checkpoint_dir = checkpoint_dir
        self.checkpoint_resume = checkpoint_resume
        self.max_retries = max_retries
        self._ocr_fn: Optional[Callable[..., str]] = None

    def _get_ocr_fn(self) -> Callable[..., str]:
        if self._ocr_fn is None:
            self._ocr_fn = _import_typhoon_ocr_document()
        return self._ocr_fn

    def _checkpoint_page_path(self, uuid: str, page_num: int) -> Optional[Path]:
        if not self.checkpoint_resume or self.checkpoint_dir is None:
            return None
        return self.checkpoint_dir / uuid / f"page_{page_num:04d}.md"

    def cleanup_checkpoint(self, uuid: str) -> None:
        if self.checkpoint_dir is None:
            return
        doc_ckpt_dir = self.checkpoint_dir / uuid
        if doc_ckpt_dir.exists():
            shutil.rmtree(doc_ckpt_dir, ignore_errors=True)

    def _ocr_single_image(self, image_path: Path, page_idx: int, total_pages: int) -> str:
        ocr_document = self._get_ocr_fn()
        task_type = "default" if "typhoon-ocr-preview" in self.model else "v1.5"

        last_exc: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                kwargs = {
                    "pdf_or_image_path": str(image_path),
                    "task_type": task_type,
                    "target_image_dim": self.max_image_dim,
                    "base_url": self.base_url,
                    "api_key": self.api_key,
                    "model": self.model,
                }
                if task_type == "v1.5":
                    kwargs["figure_language"] = "Thai"
                result = ocr_document(**kwargs)
                return str(result or "")
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    is_rate_limit = "429" in str(exc) or "rate" in str(exc).lower()
                    wait = (10.0 * attempt) if is_rate_limit else (3.0 * (2 ** (attempt - 1)))
                    logger.warning(
                        "Typhoon OCR error on page %d/%d (attempt %d/%d): %s; retrying in %.1fs",
                        page_idx,
                        total_pages,
                        attempt,
                        self.max_retries,
                        exc,
                        wait,
                    )
                    time.sleep(wait)
                else:
                    raise
        raise RuntimeError(f"Typhoon OCR failed on page {page_idx}: {last_exc}")

    def ocr_pdf(self, pdf_path: Path, item: DocumentItem) -> OcrResult:
        """Render and OCR every page in chunks of <= chunk_size with cooldown & resume."""
        probe_doc = pdfium.PdfDocument(str(pdf_path))
        try:
            total_pages = len(probe_doc)
        finally:
            probe_doc.close()

        if total_pages == 0:
            raise ValueError(f"PDF has 0 pages: {pdf_path}")

        total_chunks = math.ceil(total_pages / self.chunk_size)
        logger.info(
            "Rendering & OCRing %d page(s) in %d chunk(s) (chunk_size=%d) for: %s",
            total_pages,
            total_chunks,
            self.chunk_size,
            item.title,
        )

        page_markdowns: List[str] = []
        resumed_pages = 0

        with tempfile.TemporaryDirectory(prefix="gproc_ocr_") as tmp_dir:
            tmp_dir_path = Path(tmp_dir)

            for chunk_idx in range(total_chunks):
                start_idx = chunk_idx * self.chunk_size
                end_idx = min(start_idx + self.chunk_size, total_pages)
                chunk_num = chunk_idx + 1
                chunk_api_calls = 0

                if total_chunks > 1:
                    logger.info(
                        "  [Chunk %d/%d] Processing pages %d-%d of %d ...",
                        chunk_num,
                        total_chunks,
                        start_idx + 1,
                        end_idx,
                        total_pages,
                    )

                # Reopen PDFium per chunk so native page caches are released between chunks
                pdf_doc = pdfium.PdfDocument(str(pdf_path))
                try:
                    for idx in range(start_idx, end_idx):
                        page_num = idx + 1
                        ckpt_path = self._checkpoint_page_path(item.uuid, page_num)

                        if ckpt_path is not None and ckpt_path.exists():
                            md_page = ckpt_path.read_text(encoding="utf-8")
                            page_markdowns.append(md_page)
                            resumed_pages += 1
                            logger.debug("  Resumed page %d/%d from checkpoint", page_num, total_pages)
                            continue

                        png_path = tmp_dir_path / f"page_{page_num:04d}.png"
                        render_pdf_page_to_png(
                            pdf_doc,
                            idx,
                            png_path,
                            dpi=self.dpi,
                            max_image_dim=self.max_image_dim,
                        )
                        logger.info("  OCR page %d/%d ...", page_num, total_pages)
                        try:
                            md_page = self._ocr_single_image(png_path, page_num, total_pages)
                        finally:
                            png_path.unlink(missing_ok=True)

                        if ckpt_path is not None:
                            write_markdown_atomic(ckpt_path, md_page)

                        page_markdowns.append(md_page)
                        chunk_api_calls += 1

                        # Polite delay between pages inside the same chunk
                        if idx < end_idx - 1 and self.page_delay > 0:
                            time.sleep(self.page_delay)
                finally:
                    pdf_doc.close()

                # Cooldown pause between chunks when we actually called the API in this chunk
                if chunk_num < total_chunks and chunk_api_calls > 0 and self.chunk_cooldown > 0:
                    logger.info(
                        "  [Chunk %d/%d] Complete. Cooling down %.1fs before next chunk ...",
                        chunk_num,
                        total_chunks,
                        self.chunk_cooldown,
                    )
                    time.sleep(self.chunk_cooldown)

        if resumed_pages:
            logger.info("  Resumed %d/%d page(s) from saved checkpoints.", resumed_pages, total_pages)

        full_markdown = build_document_markdown(
            item,
            page_markdowns,
            ocr_model=self.model,
        )
        return OcrResult(
            markdown=full_markdown,
            pages=total_pages,
            page_markdowns=page_markdowns,
            resumed_pages=resumed_pages,
            chunks_total=total_chunks,
        )
