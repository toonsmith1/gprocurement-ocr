"""Unit and integration tests for gprocurement-ocr (no live API key required)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium
from bs4 import BeautifulSoup
from PIL import Image

from src.cancelled import detect_cancelled
from src.crawler import DocumentItem, find_next_page_url, parse_page_items
from src.ocr import TyphoonOcrProcessor, render_pdf_page_to_png, sanitize_filename, save_ocr_outputs
from src.state import StateStore
from src.urls_loader import derive_category_from_url, load_urls


def _create_sample_pdf(path: Path, pages: int = 2) -> None:
    """Create a valid multi-page PDF using Pillow (no external tools required)."""
    imgs = [Image.new("RGB", (600, 800), color=(255, 255, 255)) for _ in range(pages)]
    imgs[0].save(path, "PDF", save_all=True, append_images=imgs[1:])
    for img in imgs:
        img.close()


class TestUrlsLoader(unittest.TestCase):
    def test_derive_category_strips_portal_state(self) -> None:
        url = (
            "https://www.gprocurement.go.th/wps/portal/egp/Regulation/"
            "ministerial_regulations/!ut/p/z1/abc123/dz/d5/xyz/"
        )
        self.assertEqual(derive_category_from_url(url), "ministerial_regulations")

    def test_load_urls_skips_comments_blanks_and_supports_custom_category(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "urls.txt"
            p.write_text(
                "\n# comment line\n"
                "https://www.gprocurement.go.th/wps/portal/egp/Regulation/ministerial_regulations/\n"
                "   # indented comment\n"
                "my_custom_cat | https://www.gprocurement.go.th/wps/portal/egp/Regulation/other/\n"
                "https://www.gprocurement.go.th/wps/portal/egp/Regulation/ministerial_regulations/\n",
                encoding="utf-8",
            )
            targets = load_urls(p)
            self.assertEqual(len(targets), 2)
            self.assertEqual(targets[0].category, "ministerial_regulations")
            self.assertEqual(targets[1].category, "my_custom_cat")


class TestCancelledDetection(unittest.TestCase):
    def test_true_positives_text(self) -> None:
        cancelled_titles = [
            "กฎกระทรวงกําหนดกรณีการจัดซื้อจัดจ้างพัสดุโดยวิธีเฉพาะเจาะจง พ.ศ. 2560 (ยกเลิก)",
            "ประกาศคณะกรรมการ [ยกเลิก]",
            "ระเบียบกระทรวงการคลัง พ.ศ. 2560 (ยกเลิกแล้ว)",
            "กฎกระทรวง พ.ศ. 2560 (ยกเลิกโดยกฎกระทรวง พ.ศ. 2563)",
            "หนังสือเวียน ว 123 ยกเลิกแล้ว",
            "ประกาศกรมบัญชีกลาง ถูกยกเลิก",
            "แนวทางปฏิบัติ พ.ศ. 2560 - ยกเลิก",
            "Ministerial Regulation B.E. 2560 (Cancelled)",
        ]
        for title in cancelled_titles:
            with self.subTest(title=title):
                reason = detect_cancelled(title)
                self.assertIsNotNone(reason, f"Expected cancelled for: {title}")

    def test_true_positives_html_strikethrough(self) -> None:
        snippets = [
            "<td><s>กฎกระทรวง พ.ศ. 2560</s></td>",
            "<td><del>กฎกระทรวง พ.ศ. 2560</del></td>",
            '<td><span style="color:red; text-decoration: line-through;">กฎกระทรวง พ.ศ. 2560</span></td>',
            '<td class="line-through">กฎกระทรวง พ.ศ. 2560</td>',
        ]
        for html in snippets:
            with self.subTest(html=html):
                node = BeautifulSoup(html, "html.parser").find("td")
                reason = detect_cancelled("กฎกระทรวง พ.ศ. 2560", html_element=node)
                self.assertIsNotNone(reason, f"Expected strikethrough detection for: {html}")

    def test_true_negatives_active_docs_mentioning_cancel(self) -> None:
        active_titles = [
            "ยกเลิกประกาศคณะกรรมการนโยบายการจัดซื้อจัดจ้าง เรื่อง แนวทางเดิม พ.ศ. 2568",
            "ประกาศกรมบัญชีกลาง เรื่อง ยกเลิกหนังสือเวียน ว 452",
            "กฎกระทรวงยกเลิกกฎกระทรวงกำหนดกรณีการจัดซื้อจัดจ้าง พ.ศ. 2567",
            "ซักซ้อมความเข้าใจกรณีการยกเลิกสัญญาและการบอกเลิกสัญญา",
            "แนวทางปฏิบัติในการยกเลิกการจัดซื้อจัดจ้างภาครัฐ",
            "กฎกระทรวงกำหนดการกระทำอันมีลักษณะเป็นการทิ้งงาน พ.ศ. 2569",
        ]
        for title in active_titles:
            with self.subTest(title=title):
                reason = detect_cancelled(title)
                self.assertIsNone(reason, f"False positive on active doc: {title} -> {reason}")


class TestCrawlerParsing(unittest.TestCase):
    SAMPLE_HTML = """
    <html><body>
    <table><tbody>
      <tr>
        <td>กค 0405/ว 10</td>
        <td><script>setFullDateByLocale('2026/07/27')</script></td>
        <td>กฎกระทรวงทดสอบฉบับที่ 1 พ.ศ. 2569</td>
        <td>กฎ/ระเบียบ</td>
        <td><a href="/wps/wcm/connect/5fa2c834-2be0-4e7a-a1e5-dbd61f423219/test+file.PDF?MOD=AJPERES">ขนาด : 77 KB</a></td>
      </tr>
      <tr>
        <td></td>
        <td><script>setFullDateByLocale('2017/10/06')</script></td>
        <td><del>กฎกระทรวงฉบับเก่า พ.ศ. 2560</del></td>
        <td>กฎ/ระเบียบ</td>
        <td><a href="/wps/wcm/connect/088e6f93-a2f8-4bcb-9337-d0c5c20c8a1f/old.pdf?MOD=AJPERES">ขนาด : 50 KB</a></td>
      </tr>
      <tr>
        <td></td>
        <td></td>
        <td>ไฟล์แนบที่ไม่ใช่ PDF</td>
        <td>อื่น ๆ</td>
        <td><a href="/wps/wcm/connect/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/archive.zip">ขนาด : 10 KB</a></td>
      </tr>
    </tbody></table>
    <div class="pager-outer">
      <ul class="pagination">
        <li><span class="paginationspan">1</span></li>
        <li><span class="paginationspan"><a href="p0/page2_token/" title="Link to next page" id="pc123_nextPage">&gt;</a></span></li>
        <li><span class="paginationspan"><a href="p0/last_token/" title="Link to last page" id="pc123_lastPage">&gt;&gt;</a></span></li>
      </ul>
    </div>
    </body></html>
    """

    def test_parse_page_items_and_pagination(self) -> None:
        base = "https://www.gprocurement.go.th/wps/portal/egp/Regulation/ministerial_regulations/dz/d5/base/"
        items, non_pdf = parse_page_items(self.SAMPLE_HTML, base, "ministerial_regulations", page_num=1)
        self.assertEqual(non_pdf, 1)
        self.assertEqual(len(items), 2)

        self.assertEqual(items[0].uuid, "5fa2c834-2be0-4e7a-a1e5-dbd61f423219")
        self.assertEqual(items[0].doc_no, "กค 0405/ว 10")
        self.assertEqual(items[0].doc_date, "2026-07-27")
        self.assertEqual(items[0].filename, "test file.PDF")
        self.assertFalse(items[0].is_cancelled)

        self.assertEqual(items[1].uuid, "088e6f93-a2f8-4bcb-9337-d0c5c20c8a1f")
        self.assertTrue(items[1].is_cancelled)
        self.assertIn("del", items[1].cancelled_reason or "")

        next_url = find_next_page_url(self.SAMPLE_HTML, base)
        self.assertEqual(
            next_url,
            "https://www.gprocurement.go.th/wps/portal/egp/Regulation/ministerial_regulations/dz/d5/base/p0/page2_token/",
        )

    def test_find_next_page_returns_none_on_last_page(self) -> None:
        html_last = """
        <ul class="pagination">
          <li><span><a href="p0/prev/" id="pc1_prevPage">&lt;</a></span></li>
          <li><span>2</span></li>
          <li><span><span>&gt;</span></span></li>
          <li><span><span>&gt;&gt;</span></span></li>
        </ul>
        """
        self.assertIsNone(find_next_page_url(html_last, "https://example.com/list/"))


class TestStateAndCancelledIndex(unittest.TestCase):
    def test_state_persistence_and_cancelled_index(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state_path = Path(td) / "state" / "processed.json"
            index_path = Path(td) / "output" / "CANCELLED_INDEX.md"

            store = StateStore(state_path)
            store.mark_skipped_cancelled(
                uuid="11111111-2222-3333-4444-555555555555",
                category="ministerial_regulations",
                title="กฎกระทรวง | ทดสอบ (ยกเลิก)",
                doc_no="",
                doc_date="2017-10-06",
                filename="test.pdf",
                pdf_url="https://www.gprocurement.go.th/wps/wcm/connect/11111111-2222-3333-4444-555555555555/test.pdf",
                reason="Matched cancelled tag in title: (ยกเลิก)",
            )
            store.mark_failed(
                uuid="99999999-2222-3333-4444-555555555555",
                category="ministerial_regulations",
                title="เอกสารล้มเหลว",
                doc_no="",
                doc_date="2025-01-01",
                filename="fail.pdf",
                pdf_url="https://example.com/fail.pdf",
                error="timeout",
            )

            # Reload from disk
            reloaded = StateStore(state_path)
            self.assertTrue(reloaded.is_handled("11111111-2222-3333-4444-555555555555"))
            self.assertEqual(reloaded.get_status("11111111-2222-3333-4444-555555555555"), "skipped_cancelled")
            # Failed items must NOT be treated as handled so next run retries them
            self.assertFalse(reloaded.is_handled("99999999-2222-3333-4444-555555555555"))

            count = reloaded.write_cancelled_index(index_path)
            self.assertEqual(count, 1)
            md = index_path.read_text(encoding="utf-8")
            self.assertIn("กฎกระทรวง \\| ทดสอบ (ยกเลิก)", md)
            self.assertIn("ministerial_regulations", md)
            self.assertIn("Matched cancelled tag in title: (ยกเลิก)", md)


class TestOcrPipelineWithPypdfium2(unittest.TestCase):
    def test_pypdfium2_render_and_mocked_ocr_merge(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pdf_path = Path(td) / "sample.pdf"
            _create_sample_pdf(pdf_path, pages=2)

            # Verify direct pypdfium2 rendering without poppler
            png_path = Path(td) / "page1.png"
            doc = pdfium.PdfDocument(str(pdf_path))
            try:
                render_pdf_page_to_png(doc, 0, png_path, dpi=200, max_image_dim=1200)
            finally:
                doc.close()

            with Image.open(png_path) as im:
                self.assertLessEqual(max(im.size), 1200)
                self.assertGreater(im.size[0], 0)

            # Verify multi-page TyphoonOcrProcessor with mocked API
            item = DocumentItem(
                uuid="5fa2c834-2be0-4e7a-a1e5-dbd61f423219",
                category="ministerial_regulations",
                title="กฎกระทรวงทดสอบ",
                doc_no="",
                doc_date="2026-07-27",
                topic="กฎ/ระเบียบ",
                filename="sample.pdf",
                pdf_url="https://example.com/sample.pdf",
                page_num=1,
                source_page_url="https://example.com/list",
            )

            calls = []

            def fake_ocr_document(**kwargs):
                calls.append(kwargs)
                self.assertTrue(Path(kwargs["pdf_or_image_path"]).exists())
                self.assertTrue(kwargs["pdf_or_image_path"].endswith(".png"))
                return f"เนื้อหาหน้า {len(calls)}"

            proc = TyphoonOcrProcessor(
                api_key="test-key",
                model="typhoon-ocr",
                page_delay=0.0,
            )
            with patch.object(proc, "_get_ocr_fn", return_value=fake_ocr_document):
                result = proc.ocr_pdf(pdf_path, item)

            self.assertEqual(result.pages, 2)
            self.assertEqual(len(calls), 2)
            self.assertIn("<!-- Page 1 / 2 -->", result.markdown)
            self.assertIn("เนื้อหาหน้า 1", result.markdown)
            self.assertIn("<!-- Page 2 / 2 -->", result.markdown)
            self.assertIn("เนื้อหาหน้า 2", result.markdown)
            self.assertIn('uuid: "5fa2c834-2be0-4e7a-a1e5-dbd61f423219"', result.markdown)

    def test_sanitize_filename(self) -> None:
        fn = sanitize_filename("กฎกระทรวง / พ.ศ. 2569: ทดสอบ", "5fa2c834-2be0-4e7a-a1e5-dbd61f423219")
        self.assertTrue(fn.endswith("_5fa2c834.md"))
        self.assertNotIn("/", fn)
        self.assertNotIn(":", fn)

        long_thai = (
            "กฎกระทรวงกำหนดพัสดุและวิธีการจัดซื้อจัดจ้างพัสดุที่รัฐต้องการส่งเสริมหรือสนับสนุน "
            "(ฉบับที่ 4) พ.ศ. 2566 สำหรับหน่วยงานของรัฐและการบริหารพัสดุภาครัฐ"
        )
        long_fn = sanitize_filename(long_thai, "cc8d4abd-0037-44b1-b45d-537309e8315e")
        # Must stay well below Linux NAME_MAX (255 bytes) even with _part01_p001-050 and .tmp
        self.assertLessEqual(len((long_fn + ".tmp").encode("utf-8")), 200)
        self.assertTrue(long_fn.endswith("_cc8d4abd.md"))

    def test_chunking_cooldown_checkpoint_resume_and_split_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            pdf_path = td_path / "manual_5pages.pdf"
            _create_sample_pdf(pdf_path, pages=5)
            ckpt_dir = td_path / "checkpoints"
            out_dir = td_path / "output"

            item = DocumentItem(
                uuid="aaaaaaaa-1111-2222-3333-bbbbbbbbbbbb",
                category="price_manual",
                title="คู่มือราคากลางงานก่อสร้าง",
                doc_no="",
                doc_date="2026-01-01",
                topic="คู่มือ",
                filename="manual_5pages.pdf",
                pdf_url="https://example.com/manual_5pages.pdf",
                page_num=1,
                source_page_url="https://example.com/list",
            )

            # First run: simulate crash on page 4 (with chunk_size=2)
            first_run_pages = []

            def fail_on_page_4(**kwargs):
                page_no = int(Path(kwargs["pdf_or_image_path"]).stem.split("_")[1])
                first_run_pages.append(page_no)
                if page_no == 4:
                    raise RuntimeError("Simulated network error on page 4")
                return f"ข้อความหน้า {page_no}"

            proc1 = TyphoonOcrProcessor(
                api_key="test-key",
                model="typhoon-ocr",
                page_delay=0.0,
                chunk_size=2,
                chunk_cooldown=7.5,
                checkpoint_dir=ckpt_dir,
                checkpoint_resume=True,
                max_retries=1,
            )

            sleeps_run1 = []
            with patch.object(proc1, "_get_ocr_fn", return_value=fail_on_page_4), patch(
                "src.ocr.time.sleep", side_effect=sleeps_run1.append
            ):
                with self.assertRaises(RuntimeError):
                    proc1.ocr_pdf(pdf_path, item)

            self.assertEqual(first_run_pages, [1, 2, 3, 4])
            # Cooldown should have fired once after chunk 1 (pages 1-2)
            self.assertEqual(sleeps_run1, [7.5])
            # Pages 1, 2, 3 checkpoints must exist on disk
            for p in (1, 2, 3):
                self.assertTrue((ckpt_dir / item.uuid / f"page_{p:04d}.md").exists())
            self.assertFalse((ckpt_dir / item.uuid / "page_0004.md").exists())

            # Second run: resumes from page 4 without re-calling API for pages 1-3!
            second_run_pages = []

            def succeed_all(**kwargs):
                page_no = int(Path(kwargs["pdf_or_image_path"]).stem.split("_")[1])
                second_run_pages.append(page_no)
                return f"ข้อความหน้า {page_no}"

            sleeps_run2 = []
            with patch.object(proc1, "_get_ocr_fn", return_value=succeed_all), patch(
                "src.ocr.time.sleep", side_effect=sleeps_run2.append
            ):
                res = proc1.ocr_pdf(pdf_path, item)

            self.assertEqual(second_run_pages, [4, 5])
            self.assertEqual(res.pages, 5)
            self.assertEqual(res.resumed_pages, 3)
            self.assertEqual(res.chunks_total, 3)
            # Chunk 1 had 0 API calls (all resumed) -> no cooldown; Chunk 2 had API call (page 4) -> 1 cooldown before chunk 3
            self.assertEqual(sleeps_run2, [7.5])
            for p in range(1, 6):
                self.assertIn(f"ข้อความหน้า {p}", res.markdown)

            # Verify split_output=True writes index + 3 part files
            written = save_ocr_outputs(
                item,
                res,
                out_dir,
                ocr_model="typhoon-ocr",
                split_output=True,
                chunk_size=2,
            )
            self.assertEqual(len(written), 4)
            self.assertTrue(written[1].name.endswith("_part01_p001-002.md"))
            self.assertTrue(written[2].name.endswith("_part02_p003-004.md"))
            self.assertTrue(written[3].name.endswith("_part03_p005-005.md"))
            index_text = written[0].read_text(encoding="utf-8")
            self.assertIn("_part01_p001-002.md", index_text)
            self.assertIn("_part03_p005-005.md", index_text)

            # Cleanup checkpoint directory after successful save
            proc1.cleanup_checkpoint(item.uuid)
            self.assertFalse((ckpt_dir / item.uuid).exists())


if __name__ == "__main__":
    unittest.main()
