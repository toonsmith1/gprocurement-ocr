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
from src.exclude import detect_excluded, load_custom_exclude_keywords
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

    def test_doc_no_column_cancellation(self) -> None:
        title = "หลักเกณฑ์การคำนวณราคากลางงานก่อสร้างอาคาร"
        for doc_no in [
            "ยกเลิก",
            "ยกเลิกแล้ว",
            "ถูกยกเลิก",
            "ยกเลิกโดย ว 481",
            "(ยกเลิก)",
            "กค 0405/ว 123 (ยกเลิก)",
            "Cancelled",
        ]:
            with self.subTest(doc_no=doc_no):
                reason = detect_cancelled(title, doc_no=doc_no)
                self.assertIsNotNone(reason, f"Expected cancelled for doc_no={doc_no!r}")

        for normal_doc_no in ["", "กค 0405.2/ว 481", "ฉบับที่ 5", "ด่วนที่สุด ที่ กค 0433.2/ว 244"]:
            with self.subTest(normal_doc_no=normal_doc_no):
                self.assertIsNone(detect_cancelled(title, doc_no=normal_doc_no))


class TestRoutineNoticeExclusion(unittest.TestCase):
    def test_true_positives_debarment_training_and_invitations(self) -> None:
        excluded_titles = [
            "การเพิกถอนคำสั่งผู้ทิ้งงาน",
            "การเพิกถอนรายชื่อผู้ทิ้งงาน",
            "แจ้งเวียนรายชื่อผู้ทิ้งงาน บริษัท ตัวอย่าง จำกัด",
            "แจ้งเวียนชื่อผู้ทิ้งงาน",
            "แจ้งเป็นผู้ทิ้งงาน ห้างหุ้นส่วนจำกัด ก",
            "ยกเลิกการเป็นผู้ทิ้งงาน",
            "ประกาศรายชื่อผู้ทิ้งงาน ครั้งที่ 2/2569",
            "ขอเชิญเข้าร่วมการฝึกอบรมการปฏิบัติงานในระบบจัดซื้อจัดจ้างภาครัฐด้วยอิเล็กทรอนิกส์ (e-GP)",
            "ขอเชิญร่วมฝึกอบรมยื่นการข้อเสนอโดยวิธีคัดเลือกและวิธีเฉพาะเจาะจงผ่านระบบ e-GP",
            "ขอเชิญเข้าร่วมสัมมนาโครงการรับฟังและแสดงความคิดเห็นการปฏิบัติตามกฎหมาย",
            "การฝึกอบรมเชิงปฏิบัติการ การคำนวณราคากลางงานก่อสร้างของทางราชการด้วยอิเล็กทรอนิกส์",
            'โครงการฝึกอบรมหลักสูตร "หลักเกณฑ์การขึ้นทะเบียนผู้ประกอบการงานก่อสร้าง" สำหรับผู้ประกอบการ',
            "สำรวจความต้องการอบรมในหลักสูตรฝึกอบรมให้ความรู้เกี่ยวกับ พ.ร.บ. 2560",
            "ขอเชิญเข้าร่วมการประชุมกลุ่มย่อย (Focus Group) เกี่ยวกับสินค้าที่จะเพิ่มเติมในระบบ e - catalog",
            "ขอเชิญบันทึกข้อมูลสินค้าในระบบข้อมูลสินค้า (Electronic Catalog : e - catalog)",
            "ขอเชิญบันทึกสินค้าในระบบข้อมูลสินค้า (e - catalog)",
            "ขยายระยะเวลาบันทึกข้อมูลสินค้าในระบบข้อมูลสินค้า (Electronic Catalog : e - catalog)",
            "สำรวจความเห็นเพื่อเพิ่มประสิทธิภาพระบบการจัดซื้อจัดจ้างภาครัฐด้วยอิเล็กทรอนิกส์ (e-GP)",
            "การรับฟังความคิดเห็นร่างหลักเกณฑ์และวิธีการประเมินผลการปฏิบัติงานของผู้ประกอบการงานก่อสร้าง",
            "ขอความอนุเคราะห์พิจารณาร่างรายละเอียดคุณลักษณะเฉพาะ (Specification) ของสินค้า",
        ]
        for title in excluded_titles:
            with self.subTest(title=title):
                reason = detect_excluded(title)
                self.assertIsNotNone(reason, f"Expected excluded for: {title}")

    def test_true_negatives_legal_guidelines_and_pricing_rules_must_stay(self) -> None:
        kept_titles = [
            "แนวทางการแจ้งเป็นผู้ทิ้งงานตามพระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560",
            "การกำหนดแบบแจ้งผู้ทิ้งงาน",
            "หลักเกณฑ์และวิธีการเพิกถอนการเป็นผู้ทิ้งงาน",
            "ซ้อมความเข้าใจการสั่งให้เป็นผู้ทิ้งงานและการเพิกถอนการเป็นผู้ทิ้งงาน",
            "กฎกระทรวงกำหนดการกระทำอันมีลักษณะเป็นการทิ้งงาน พ.ศ. 2569",
            "การขึ้นใช้งานระบบประเมินผลการปฏิบัติงานของผู้ประกอบการในระบบ e-GP",
            "เรื่อง การประกาศอัตราดอกเบี้ยเงินกู้สำหรับใช้เป็นเกณฑ์ในการคำนวณราคากลางงานก่อสร้างพร้อมตาราง Factor F",
            "เรื่อง บัญชีค่าแรงงานสำหรับการถอดแบบคำนวณราคากลางงานก่อสร้าง",
            "หลักเกณฑ์ราคากลางการจ้างที่ปรึกษาฉบับใหม่",
            "การยกเลิกการไม่เปิดเผยสรุปข้อมูลการเสนอราคาเบื้องต้น",
            "ขอยกเลิกหนังสือกรมบัญชีกลาง ด่วนที่สุด ที่ กค 0405.2/ว 50 ลงวันที่ 31 มกราคม 2562",
            "สินค้าสำหรับดำเนินการจัดซื้อด้วยวิธีตลาดอิเล็กทรอนิกส์ (e - market) เพิ่มเติม",
            "ขยายระยะเวลาบันทึกข้อมูลย้อนหลังสำหรับการจ้างออกแบบหรือควบคุมงานก่อสร้างผ่านระบบ e-GP",
            "คู่มือแนวทางการประกาศรายละเอียดข้อมูลราคากลางและการคำนวณราคากลาง",
            "หลักเกณฑ์การเบิกจ่ายค่าตอบแทนบุคคลหรือคณะกรรมการ",
        ]
        for title in kept_titles:
            with self.subTest(title=title):
                reason = detect_excluded(title)
                self.assertIsNone(reason, f"False positive exclusion on legal doc: {title} -> {reason}")

    def test_custom_keywords_and_file_loader(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            kw_file = Path(td) / "exclude_keywords.txt"
            kw_file.write_text(
                "# comment\nประชาสัมพันธ์กิจกรรม\nre:^แจ้งปิดปรับปรุงระบบ\n",
                encoding="utf-8",
            )
            kws = load_custom_exclude_keywords(
                env_keywords="กิจกรรมจิตอาสา,  ",
                keywords_file=kw_file,
            )
            self.assertEqual(len(kws), 3)
            self.assertIsNotNone(detect_excluded("แจ้งปิดปรับปรุงระบบ e-GP ชั่วคราว", enable_builtin=False, custom_keywords=kws))
            self.assertIsNotNone(detect_excluded("เชิญร่วมกิจกรรมจิตอาสา", enable_builtin=False, custom_keywords=kws))
            self.assertIsNone(detect_excluded("แนวทางปฏิบัติ e-GP", enable_builtin=False, custom_keywords=kws))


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
        <td><script>setFullDateByLocale('2026/09/18')</script></td>
        <td>การเพิกถอนคำสั่งผู้ทิ้งงาน</td>
        <td>กฎ/ระเบียบ</td>
        <td><a href="/wps/wcm/connect/22222222-3333-4444-5555-666666666666/debar.pdf?MOD=AJPERES">ขนาด : 30 KB</a></td>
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
        self.assertEqual(len(items), 3)

        self.assertEqual(items[0].uuid, "5fa2c834-2be0-4e7a-a1e5-dbd61f423219")
        self.assertEqual(items[0].doc_no, "กค 0405/ว 10")
        self.assertEqual(items[0].doc_date, "2026-07-27")
        self.assertEqual(items[0].filename, "test file.PDF")
        self.assertFalse(items[0].is_cancelled)
        self.assertFalse(items[0].is_excluded)

        self.assertEqual(items[1].uuid, "088e6f93-a2f8-4bcb-9337-d0c5c20c8a1f")
        self.assertTrue(items[1].is_cancelled)
        self.assertFalse(items[1].is_excluded)
        self.assertIn("del", items[1].cancelled_reason or "")

        self.assertEqual(items[2].uuid, "22222222-3333-4444-5555-666666666666")
        self.assertFalse(items[2].is_cancelled)
        self.assertTrue(items[2].is_excluded)
        self.assertIn("debarment", items[2].excluded_reason or "")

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
            excluded_index_path = Path(td) / "output" / "EXCLUDED_INDEX.md"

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
            store.mark_skipped_excluded(
                uuid="22222222-3333-4444-5555-666666666666",
                category="cgd_letter",
                title="การเพิกถอนคำสั่งผู้ทิ้งงาน",
                doc_no="",
                doc_date="2026-09-18",
                filename="debar.pdf",
                pdf_url="https://www.gprocurement.go.th/wps/wcm/connect/22222222-3333-4444-5555-666666666666/debar.pdf",
                reason="Excluded routine notice (debarment order/revocation): การเพิกถอนคำสั่งผู้ทิ้งงาน",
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
            self.assertTrue(reloaded.is_handled("22222222-3333-4444-5555-666666666666"))
            self.assertFalse(reloaded.is_handled("22222222-3333-4444-5555-666666666666", include_excluded=False))
            # Failed items must NOT be treated as handled so next run retries them
            self.assertFalse(reloaded.is_handled("99999999-2222-3333-4444-555555555555"))

            # CANCELLED_INDEX.md stays pure (does NOT include excluded notices)
            count = reloaded.write_cancelled_index(index_path)
            self.assertEqual(count, 1)
            md = index_path.read_text(encoding="utf-8")
            self.assertIn("กฎกระทรวง \\| ทดสอบ (ยกเลิก)", md)
            self.assertNotIn("การเพิกถอนคำสั่งผู้ทิ้งงาน", md)

            # EXCLUDED_INDEX.md records only excluded notices
            ex_count = reloaded.write_excluded_index(excluded_index_path)
            self.assertEqual(ex_count, 1)
            ex_md = excluded_index_path.read_text(encoding="utf-8")
            self.assertIn("การเพิกถอนคำสั่งผู้ทิ้งงาน", ex_md)
            self.assertIn("22222222-3333-4444-5555-666666666666", ex_md)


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


class TestRcloneAutoSync(unittest.TestCase):
    def test_resolve_destination_priority(self) -> None:
        from src.sync_rclone import resolve_rclone_destination

        self.assertEqual(
            resolve_rclone_destination("custom:my_folder", "/usr/bin/rclone"),
            "custom:my_folder",
        )
        with patch("src.sync_rclone.list_rclone_remotes", return_value=["other:", "gdrive:"]):
            self.assertEqual(resolve_rclone_destination("", "/usr/bin/rclone"), "gdrive:gprocurement-ocr")
        with patch("src.sync_rclone.list_rclone_remotes", return_value=["seeddrive:"]):
            self.assertEqual(resolve_rclone_destination("", "/usr/bin/rclone"), "seeddrive:gprocurement-ocr")
        with patch("src.sync_rclone.list_rclone_remotes", return_value=["a:", "b:"]):
            self.assertIsNone(resolve_rclone_destination("", "/usr/bin/rclone"))

    def test_sync_output_with_rclone_uses_copy_only(self) -> None:
        from src.sync_rclone import sync_output_with_rclone

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "output"
            out_dir.mkdir()
            (out_dir / "test.md").write_text("# ok", encoding="utf-8")

            fake_proc = type("Proc", (), {"returncode": 0, "stdout": "", "stderr": ""})()
            with patch("src.sync_rclone.find_rclone_binary", return_value="/usr/bin/rclone"), patch(
                "src.sync_rclone.list_rclone_remotes", return_value=["gdrive:"]
            ), patch("src.sync_rclone.subprocess.run", return_value=fake_proc) as mock_run:
                res = sync_output_with_rclone(out_dir, "")

            self.assertTrue(res.attempted)
            self.assertTrue(res.succeeded)
            self.assertEqual(res.destination, "gdrive:gprocurement-ocr")
            called_cmd = mock_run.call_args[0][0]
            self.assertEqual(called_cmd[:4], ["/usr/bin/rclone", "copy", str(out_dir), "gdrive:gprocurement-ocr"])


class TestPortalPaginationAndConsultFilters(unittest.TestCase):
    def test_resolve_portal_url_prevents_p0_nesting_and_strips_fragment(self) -> None:
        from src.crawler import _resolve_portal_url

        cur = "https://www.gprocurement.go.th/wps/portal/egp/Regulation/Diagnosis_Diag_Committee/!ut/p/z1/abc/p0/IZ7_XYZ=2/#top"
        nxt = "p0/IZ7_XYZ=3/"
        resolved = _resolve_portal_url(cur, nxt)
        self.assertEqual(
            resolved,
            "https://www.gprocurement.go.th/wps/portal/egp/Regulation/Diagnosis_Diag_Committee/!ut/p/z1/abc/p0/IZ7_XYZ=3/",
        )
        self.assertEqual(resolved.count("/p0/"), 1)
        self.assertNotIn("#", resolved)

    def test_urls_loader_supports_min_year_option(self) -> None:
        from src.urls_loader import load_urls, normalize_year_to_ce

        self.assertEqual(normalize_year_to_ce(2567), 2024)
        self.assertEqual(normalize_year_to_ce("2024"), 2024)
        self.assertIsNone(normalize_year_to_ce(""))

        with tempfile.TemporaryDirectory() as td:
            uf = Path(td) / "urls.txt"
            uf.write_text(
                "ข้อหารือ_กวจ | https://www.gprocurement.go.th/wps/portal/egp/Regulation/Diagnosis_Diag_Committee/ | min_year=2567\n"
                "https://www.gprocurement.go.th/wps/portal/egp/Regulation/ministerial_regulations/\n",
                encoding="utf-8",
            )
            targets = load_urls(uf)
        self.assertEqual(len(targets), 2)
        self.assertEqual(targets[0].min_year_ce, 2024)
        self.assertIsNone(targets[1].min_year_ce)

    def test_exclude_group5_only_hits_consultations_not_circulars(self) -> None:
        from src.exclude import detect_excluded

        t2535 = "ข้อหารือแนวทางปฏิบัติตามระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ พ.ศ. 2535"
        self.assertIsNotNone(detect_excluded(t2535, category="ข้อหารือ_กวจ"))
        # Circular letter (/ว XXX) must NEVER be excluded by Group 5
        t_circ = "กค (กวจ) 0405.2/ว 123 ซ้อมความเข้าใจมาตรการให้ความช่วยเหลือผู้ประกอบการโควิด"
        self.assertIsNone(detect_excluded(t_circ, category="ข้อหารือ_กวจ"))
        # Consultation mentioning COVID temporary relief IS excluded
        t_covid = "ข้อหารือการคิดค่าปรับเป็นอัตราร้อยละ 0 ในช่วงสถานการณ์โรคติดเชื้อไวรัสโคโรนา 2019"
        self.assertIsNotNone(detect_excluded(t_covid, category="ข้อหารือ_กวจ", topic="ข้อวินิจฉัย ข้อหารือ"))
        # Foundational early 2560-Act consultation MUST NOT be excluded
        t_keep = "ข้อหารือการสืบราคาโดยวิธีเฉพาะเจาะจง และความหมายของคำว่าไม่ได้ผลดี"
        self.assertIsNone(detect_excluded(t_keep, category="ข้อหารือ_กวจ"))

    def test_crawl_category_early_stop_after_two_older_pages(self) -> None:
        from src.crawler import GProcurementCrawler

        def make_html(page: int, date_str: str, next_href: str | None) -> str:
            uid = f"00000000-0000-0000-0000-00000000000{page}"
            nxt = f'<a id="wcm_nextPage" href="{next_href}">&gt;</a>' if next_href else ""
            return f"""
            <html><body>
              <table><tr>
                <td>ที่ กค (กวจ) 0405.2/{page}</td>
                <td><script>setFullDateByLocale('{date_str}')</script></td>
                <td>ข้อหารือทดสอบหน้าที่ {page}</td>
                <td>ข้อวินิจฉัย ข้อหารือ</td>
                <td><a href="/wps/wcm/connect/{uid}/doc{page}.pdf">PDF</a></td>
              </tr></table>
              <div class="pager-outer">{nxt}</div>
            </body></html>
            """

        pages = {
            "https://example.test/start/": make_html(1, "2024-05-01", "p0/page=2/"),
            "https://example.test/start/p0/page=2/": make_html(2, "2023-11-01", "p0/page=3/"),
            "https://example.test/start/p0/page=3/": make_html(3, "2023-06-01", "p0/page=4/"),
            "https://example.test/start/p0/page=4/": make_html(4, "2022-01-01", None),
        }

        class FakeResp:
            def __init__(self, url: str, text: str) -> None:
                self.url = url
                self.text = text
                self.encoding = "utf-8"
                self.apparent_encoding = "utf-8"

        crawler = GProcurementCrawler(delay_min=0, delay_max=0)
        with patch.object(crawler, "_request_with_retry", side_effect=lambda u, **kw: FakeResp(u, pages[u])):
            res = crawler.crawl_category("ข้อหารือ_กวจ", "https://example.test/start/", min_year_ce=2024)

        self.assertEqual(res.pages_crawled, 3)  # stops after pages 2 & 3 are both older than 2024
        self.assertFalse(res.items[0].is_excluded)
        self.assertTrue(res.items[1].is_excluded)
        self.assertTrue(res.items[2].is_excluded)

    def test_triage_filter_prioritizes_keep_core_first(self) -> None:
        from run import _apply_triage_filter
        from src.crawler import DocumentItem

        def mk(uid: str, title: str) -> DocumentItem:
            return DocumentItem(
                uuid=uid, category="ข้อหารือ_กวจ", title=title, doc_no="", doc_date="2020-01-01",
                topic="ข้อวินิจฉัย ข้อหารือ", filename="a.pdf", pdf_url="https://x/a.pdf",
                page_num=1, source_page_url="https://x/",
            )

        items = [mk("u1", "old 2535"), mk("u2", "check case"), mk("u3", "core principle")]
        tmap = {
            "u1": {"tier": "SKIP_EXPIRED", "reason": "2535"},
            "u2": {"tier": "KEEP_CHECK", "reason": "narrow"},
            "u3": {"tier": "KEEP_CORE", "reason": "landmark"},
        }
        out = _apply_triage_filter(items, tmap, ("KEEP_CORE", "KEEP_CHECK"))
        self.assertEqual([it.uuid for it in out], ["u3", "u2", "u1"])
        self.assertIsNone(out[0].excluded_reason)
        self.assertIsNotNone(out[2].excluded_reason)
        self.assertIn("Triage SKIP_EXPIRED", out[2].excluded_reason or "")

    def test_seedhost_consult_triage_defaults_and_split_resilience(self) -> None:
        from scripts import seedhost_consult_triage as triage
        from src.crawler import DocumentItem

        defaults = triage.parse_args([])
        self.assertEqual(defaults.batch_size, 10)
        self.assertEqual(defaults.timeout, 120.0)

        items = [
            DocumentItem(
                uuid=f"u{i}",
                category="ข้อหารือ_กวจ",
                title=f"ข้อหารือ {i}",
                doc_no="",
                doc_date="2024-01-01",
                topic="ข้อวินิจฉัย ข้อหารือ",
                filename=f"doc{i}.pdf",
                pdf_url=f"https://x/{i}.pdf",
                page_num=1,
                source_page_url="https://x/",
            )
            for i in range(10)
        ]

        def fake_batch(client: object, model: str, batch: list, *, max_retries: int = 3) -> dict:
            if len(batch) == 10:
                raise TimeoutError("Request timed out.")
            if batch[0].uuid == "u0":
                return {
                    it.uuid.lower(): {"tier": "KEEP_CORE", "reason": "ok", "keywords": []}
                    for it in batch
                }
            raise TimeoutError("Request timed out.")

        with patch.object(triage, "_call_typhoon_batch", side_effect=fake_batch):
            triage_map, failed_uuids = triage._triage_chunk_with_split(None, "m", items)

        self.assertEqual(len(triage_map), 5)
        self.assertEqual(len(failed_uuids), 5)
        self.assertTrue(set(triage_map.keys()).isdisjoint(failed_uuids))


if __name__ == "__main__":
    unittest.main()
