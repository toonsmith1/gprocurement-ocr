"""Unit tests for the Neuro-Link Brain builder (src/brain/)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.brain.extractor import (
    detect_doc_type,
    detect_language,
    extract_edition,
    extract_rule_topics,
    extract_sections,
    extract_year_be,
)
from src.brain.graph import build_neuro_graph_json, resolve_bidirectional_synapses
from src.brain.models import Neuron, make_canonical_note_name
from src.brain.vault_writer import USER_NOTES_END_MARKER, USER_NOTES_HEADER, write_vault


class TestBrainExtractor(unittest.TestCase):
    def test_extract_sections_thai_and_english(self) -> None:
        thai_text = "อาศัยอำนาจตามความในมาตรา ๕ วรรคหนึ่ง และมาตรา ๕๖ วรรคหนึ่ง (๒) และมาตรา 109 (6)"
        self.assertEqual(extract_sections(thai_text), ["มาตรา 5", "มาตรา 56", "มาตรา 109"])

        en_text = "By virtue of Section 5 paragraph one and Section 56 (2) of the Act."
        self.assertEqual(extract_sections(en_text), ["มาตรา 5", "มาตรา 56"])

    def test_detect_doc_type_language_year_edition(self) -> None:
        title = "กฎกระทรวงกำหนดกรณีการจัดซื้อจัดจ้างพัสดุโดยวิธีเฉพาะเจาะจง (ฉบับที่ ๖) พ.ศ. ๒๕๖๘"
        self.assertEqual(detect_doc_type(title, "ministerial_regulations"), "กฎกระทรวง")
        self.assertEqual(detect_language(title, ""), "th")
        self.assertEqual(extract_year_be(title, "", ""), 2568)
        self.assertEqual(extract_edition(title, ""), 6)
        self.assertIn("วิธีเฉพาะเจาะจง", extract_rule_topics(title, ""))

        en_title = "Ministerial Regulation Prescribing of Fees for Design B.E. 2560 (A.D. 2017)"
        self.assertEqual(detect_language(en_title, "คำแปลอย่างไม่เป็นทางการ By virtue of Section 5 of the Act on Public Procurement and Supplies Administration"), "en")
        self.assertEqual(extract_year_be(en_title, "", ""), 2560)

        # Regulation referencing the Act in its title must still be classified as กฎกระทรวง, not พ.ร.บ.
        mr_citing_act = "กฎกระทรวงกำหนดให้หน่วยงานอื่นเป็นหน่วยงานของรัฐตามพระราชบัญญัติการจัดซื้อจัดจ้าง พ.ศ. 2560"
        self.assertEqual(detect_doc_type(mr_citing_act, "ministerial_regulations"), "กฎกระทรวง")

    def test_canonical_note_name_utf8_safe_and_preserves_year(self) -> None:
        long_title = (
            "กฎกระทรวงกำหนดพัสดุและวิธีการจัดซื้อจัดจ้างพัสดุที่รัฐต้องการส่งเสริมหรือสนับสนุน "
            "(ฉบับที่ 4) พ.ศ. 2566 สำหรับหน่วยงานของรัฐและการบริหารพัสดุภาครัฐ"
        )
        name = make_canonical_note_name(long_title, "cc8d4abd-0037-44b1-b45d-537309e8315e")
        self.assertLessEqual(len((name + ".md.tmp").encode("utf-8")), 200)
        self.assertIn("พ.ศ. 2566", name)
        self.assertIn("(ฉบับที่ 4)", name)

    def test_chapter7_consultant_isolation_from_chapter6(self) -> None:
        # Consultant hiring (Chapter 7, Sec 69-78) mentions the same 3 method names
        # but must NEVER be lumped into Chapter 6 general methods (Sec 55-56)!
        topics = extract_rule_topics(
            "แนวทางการจ้างที่ปรึกษา",
            "อาศัยอำนาจตามมาตรา 69 มาตรา 70 การจ้างที่ปรึกษาทำได้ 3 วิธี คือ วิธีประกาศเชิญชวนทั่วไป วิธีคัดเลือก และวิธีเฉพาะเจาะจง",
        )
        self.assertEqual(topics[0], "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา")
        self.assertNotIn("วิธีคัดเลือกและเชิญชวนทั่วไป", topics)
        self.assertNotIn("วิธีเฉพาะเจาะจง", topics)

        # Unrelated circular mentioning 'ที่ปรึกษา' once in passing boilerplate must NOT be tagged as consultant hiring
        debar_topics = extract_rule_topics(
            "การกำหนดแบบแจ้งผู้ทิ้งงาน",
            "การแจ้งเวียนชื่อผู้ทิ้งงานตามมาตรา 109 ให้ครอบคลุมผู้ประกอบการ ที่ปรึกษา หรือผู้รับจ้างที่ทิ้งงาน",
        )
        self.assertIn("การทิ้งงาน", debar_topics)
        self.assertNotIn("ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา", debar_topics)


class TestBidirectionalGraphAndVaultWriter(unittest.TestCase):
    def _make_neuron(
        self,
        nid: str,
        uuid: str,
        title: str,
        *,
        status: str = "active",
        year_be: int = 2561,
        lang: str = "th",
        body: str = "เนื้อหาตัวอย่าง มาตรา 56",
        amends: list | None = None,
        supersedes: list | None = None,
    ) -> Neuron:
        return Neuron(
            id=nid,
            uuid=uuid,
            note_name=make_canonical_note_name(title, uuid),
            title=title,
            category="ministerial_regulations",
            doc_type="กฎกระทรวง",
            lang=lang,
            status=status,
            doc_no="",
            doc_date=f"{year_be - 543}-01-01",
            year_be=year_be,
            edition=None,
            source_url="https://example.com/doc.pdf",
            source_filename="doc.pdf",
            source_md_path="output/ministerial_regulations/doc.md",
            pages=2,
            content_hash="abc123",
            body_markdown=body,
            cites_sections=["มาตรา 56"],
            topics=["วิธีเฉพาะเจาะจง"],
            summary_1line=f"สรุป {title}",
            amends=amends or [],
            supersedes=supersedes or [],
            ai_enriched=True,
            ai_model="typhoon-v2.5-30b-a3b-instruct",
        )

    def test_temporal_and_cross_language_guards(self) -> None:
        # Older 2560 law must NEVER supersede newer 2562 law; EN translation must NEVER amend TH original
        n_2560 = self._make_neuron(
            "MR-2560-aaaaaaaa", "aaaaaaaa-0000-0000-0000-000000000001", "กฎกระทรวง พ.ศ. 2560",
            year_be=2560, supersedes=["MR-2562-bbbbbbbb"],
        )
        n_2562 = self._make_neuron(
            "MR-2562-bbbbbbbb", "bbbbbbbb-0000-0000-0000-000000000002", "กฎกระทรวง พ.ศ. 2562",
            year_be=2562, body="ให้ยกเลิกกฎกระทรวง พ.ศ. 2560", supersedes=["MR-2560-aaaaaaaa"],
        )
        n_en = self._make_neuron(
            "MR-2562-cccccccc", "cccccccc-0000-0000-0000-000000000003", "Ministerial Regulation B.E. 2562",
            year_be=2562, lang="en", amends=["MR-2562-bbbbbbbb"],
        )
        resolve_bidirectional_synapses([n_2560, n_2562, n_en])

        # 2562 validly supersedes 2560 (forward in time + explicit repeal phrase)
        self.assertEqual(n_2560.status, "superseded")
        self.assertEqual(n_2560.superseded_by, ["MR-2562-bbbbbbbb"])
        # 2560 could NOT supersede 2562 (downgraded to related, status stays active!)
        self.assertEqual(n_2562.status, "active")
        self.assertEqual(n_2562.superseded_by, [])
        # EN translation could NOT amend TH original (downgraded to related!)
        self.assertEqual(n_en.amends, [])
        self.assertIn("MR-2562-bbbbbbbb", n_en.related)

    def test_bidirectional_status_propagation_and_user_notes_preserved(self) -> None:
        n_old = self._make_neuron(
            "MR-2560-11111111", "11111111-0000-0000-0000-000000000001", "กฎกระทรวง พ.ศ. 2560 (ยกเลิก)", status="cancelled", year_be=2560
        )
        n_base = self._make_neuron(
            "MR-2561-22222222", "22222222-0000-0000-0000-000000000002", "กฎกระทรวง พ.ศ. 2561", year_be=2561, supersedes=["MR-2560-11111111"]
        )
        n_amend = self._make_neuron(
            "MR-2568-33333333", "33333333-0000-0000-0000-000000000003", "กฎกระทรวง (ฉบับที่ 6) พ.ศ. 2568", year_be=2568, amends=["MR-2561-22222222"]
        )
        neurons = [n_old, n_base, n_amend]

        resolve_bidirectional_synapses(neurons)

        self.assertEqual(n_old.status, "cancelled")
        self.assertEqual(n_old.superseded_by, ["MR-2561-22222222"])
        self.assertEqual(n_base.status, "amended")
        self.assertEqual(n_base.amended_by, ["MR-2568-33333333"])
        self.assertEqual(n_amend.status, "active")

        graph = build_neuro_graph_json(neurons)
        self.assertEqual(graph["meta"]["total_neurons"], 3)
        self.assertEqual(len(graph["chains"]["amendments"]), 1)
        self.assertEqual(len(graph["chains"]["supersessions"]), 1)

        with tempfile.TemporaryDirectory() as td:
            vault = Path(td) / "vault"
            write_vault(vault, neurons, graph)

            self.assertTrue((vault / "00_MOC" / "BRAIN_MAP.md").exists())
            self.assertTrue((vault / "00_MOC" / "หัวข้อ" / "วิธีเฉพาะเจาะจง.md").exists())
            self.assertTrue((vault / "00_MOC" / "มาตรา" / "มาตรา_56.md").exists())
            self.assertTrue((vault / "99_System" / "neuro_graph.json").exists())
            self.assertTrue((vault / ".obsidian" / "graph.json").exists())

            # Simulate user writing personal notes inside Obsidian, then re-running write_vault
            base_file = vault / n_base.vault_rel_path
            original = base_file.read_text(encoding="utf-8")
            custom_note = "โน้ตส่วนตัวของฉัน: ระวังข้อ 3 เวลาจัดซื้อเร่งด่วน!"
            modified = original.replace(
                "_พื้นที่สำหรับจดบันทึกส่วนตัวใน Obsidian (สคริปต์ build_brain.py จะไม่เขียนทับส่วนนี้)_",
                custom_note,
            )
            base_file.write_text(modified, encoding="utf-8")

            # Rebuild vault and assert personal note is 100% preserved!
            write_vault(vault, neurons, graph)
            rebuilt = base_file.read_text(encoding="utf-8")
            self.assertIn(USER_NOTES_HEADER, rebuilt)
            self.assertIn(custom_note, rebuilt)
            self.assertIn(USER_NOTES_END_MARKER, rebuilt)

            # Verify neuro_graph.json is valid JSON
            g_disk = json.loads((vault / "99_System" / "neuro_graph.json").read_text(encoding="utf-8"))
            self.assertEqual(g_disk["nodes"]["MR-2561-22222222"]["status"], "amended")


class TestLegalLifecycleMechanisms(unittest.TestCase):
    def test_retroactive_cancellation_via_state_and_cancelled_index(self) -> None:
        from src.brain.graph import load_neurons_from_project
        from src.brain.models import BrainConfig
        from src.state import StateStore

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out_dir = root / "output"
            cat_dir = out_dir / "ระเบียบ"
            cat_dir.mkdir(parents=True)

            doc_uuid = "11112222-3333-4444-5555-666677778888"
            md_file = cat_dir / "reg_2560.md"
            md_file.write_text(
                "---\n"
                f'uuid: "{doc_uuid}"\n'
                'title: "ระเบียบตัวอย่าง พ.ศ. 2560"\n'
                'category: "ระเบียบ"\n'
                'doc_date: "2017-08-23"\n'
                "pages: 3\n"
                "---\n\n"
                "เนื้อหาประวัติศาสตร์สำคัญสำหรับตรวจสัญญาเก่า มาตรา 56 ข้อ 27\n",
                encoding="utf-8",
            )

            # 1. Simulate StateStore marking done first, then retroactively revoked on site
            st = StateStore(root / "state" / "processed.json")
            st.mark_done(
                uuid=doc_uuid,
                category="ระเบียบ",
                title="ระเบียบตัวอย่าง พ.ศ. 2560",
                doc_no="",
                doc_date="2017-08-23",
                filename="reg_2560.pdf",
                pdf_url=f"https://www.gprocurement.go.th/wps/wcm/connect/{doc_uuid}/reg_2560.pdf",
                md_path="output/ระเบียบ/reg_2560.md",
                pages=3,
                ocr_model="typhoon-ocr",
            )
            self.assertEqual(st.get_status(doc_uuid), "done")

            st.mark_revoked_after_ocr(
                uuid=doc_uuid,
                category="ระเบียบ",
                title="ระเบียบตัวอย่าง พ.ศ. 2560 (ยกเลิก)",
                doc_no="",
                doc_date="2017-08-23",
                filename="reg_2560.pdf",
                pdf_url=f"https://www.gprocurement.go.th/wps/wcm/connect/{doc_uuid}/reg_2560.pdf",
                reason="Matched cancelled tag in title: (ยกเลิก)",
            )
            self.assertEqual(st.get_status(doc_uuid), "revoked_after_ocr")
            self.assertTrue(st.is_handled(doc_uuid))
            self.assertEqual(st.get(doc_uuid)["md_path"], "output/ระเบียบ/reg_2560.md")
            count = st.write_cancelled_index(out_dir / "CANCELLED_INDEX.md")
            self.assertEqual(count, 1)

            # 2. Load from output_dir ONLY (missing state/processed.json — simulating Google Drive pull!)
            cfg = BrainConfig(
                project_root=root,
                output_dir=out_dir,
                state_file=root / "nonexistent_state.json",
                vault_dir=root / "vault",
                enrichment_cache_file=root / "state" / "cache.json",
            )
            neurons = load_neurons_from_project(cfg)
            self.assertEqual(len(neurons), 1)
            n = neurons[0]
            self.assertEqual(n.status, "cancelled")
            self.assertIn("ยกเลิก", n.cancelled_reason)
            # Historical OCR text MUST be preserved!
            self.assertIn("เนื้อหาประวัติศาสตร์สำคัญสำหรับตรวจสัญญาเก่า", n.body_markdown)

    def test_circular_repeal_and_chronological_timeline(self) -> None:
        n_base = Neuron(
            id="REG-2560-00000001", uuid="00000001-0000-0000-0000-000000000001",
            note_name="ระเบียบ พ.ศ. 2560", title="ระเบียบกระทรวงการคลัง พ.ศ. 2560",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2017-08-23", year_be=2560, edition=1,
            source_url="", source_filename="", source_md_path="a.md", pages=10,
            content_hash="h1", body_markdown="ข้อ 27", topics=["การทิ้งงาน"],
        )
        n_v3 = Neuron(
            id="REG-2569-00000003", uuid="00000003-0000-0000-0000-000000000003",
            note_name="ระเบียบ ฉบับที่ 3 พ.ศ. 2569", title="ระเบียบกระทรวงการคลัง (ฉบับที่ 3) พ.ศ. 2569",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2026-02-01", year_be=2569, edition=3,
            source_url="", source_filename="", source_md_path="c.md", pages=5,
            content_hash="h3", body_markdown="ให้ยกเลิกความในข้อ 193", topics=["การทิ้งงาน"],
            amends=["REG-2560-00000001"], effective_date="2569-05-01",
            amendment_details=["หมวดผู้ทิ้งงาน: ระบบคะแนนความเสียหายสะสม 30-720 วัน"],
        )
        n_v2 = Neuron(
            id="REG-2564-00000002", uuid="00000002-0000-0000-0000-000000000002",
            note_name="ระเบียบ ฉบับที่ 2 พ.ศ. 2564", title="ระเบียบกระทรวงการคลัง (ฉบับที่ 2) พ.ศ. 2564",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2021-03-01", year_be=2564, edition=2,
            source_url="", source_filename="", source_md_path="b.md", pages=2,
            content_hash="h2", body_markdown="เพิ่มข้อ 27 วรรคหก", topics=["การทิ้งงาน"],
            amends=["REG-2560-00000001"], effective_date="2564-03-19",
            amendment_details=["ข้อ 27 วรรคหก: รองรับการประชุมผ่านสื่ออิเล็กทรอนิกส์"],
        )
        # Circular letter superseding an older circular letter using Thai circular phrasing
        cir_old = Neuron(
            id="CIR-2563-00000004", uuid="00000004-0000-0000-0000-000000000004",
            note_name="ว 100 พ.ศ. 2563", title="แนวทางปฏิบัติ ว 100 พ.ศ. 2563",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ว 100", doc_date="2020-05-01", year_be=2563, edition=None,
            source_url="", source_filename="", source_md_path="d.md", pages=2,
            content_hash="h4", body_markdown="แนวทางเดิม", topics=["การทิ้งงาน"],
        )
        cir_new = Neuron(
            id="CIR-2568-00000005", uuid="00000005-0000-0000-0000-000000000005",
            note_name="ว 200 พ.ศ. 2568", title="แนวทางปฏิบัติใหม่ ว 200 พ.ศ. 2568",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ว 200", doc_date="2025-05-01", year_be=2568, edition=None,
            source_url="", source_filename="", source_md_path="e.md", pages=2,
            content_hash="h5", body_markdown="ขอยกเลิกหนังสือ ว 100 และให้ใช้แนวทางปฏิบัติตามหนังสือฉบับนี้แทน",
            topics=["การทิ้งงาน"], supersedes=["CIR-2563-00000004"],
        )

        # Intentionally pass v3 before v2 to test chronological sorting
        neurons = [n_base, n_v3, n_v2, cir_old, cir_new]
        resolve_bidirectional_synapses(neurons)

        self.assertEqual(n_base.status, "amended")
        self.assertEqual(n_base.amended_by, ["REG-2564-00000002", "REG-2569-00000003"])
        self.assertEqual(cir_old.status, "superseded")
        self.assertEqual(cir_old.superseded_by, ["CIR-2568-00000005"])

    def test_cascade_stale_warnings_overrides_and_changelog(self) -> None:
        from src.brain.graph import (
            apply_legal_overrides,
            compute_and_record_changelog,
            compute_cascade_stale_warnings,
        )

        n_law = Neuron(
            id="REG-2560-aaaaaaaa", uuid="aaaaaaaa-0000-0000-0000-000000000010",
            note_name="ระเบียบ พ.ศ. 2560", title="ระเบียบ พ.ศ. 2560",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2017-08-23", year_be=2560, edition=1,
            source_url="", source_filename="", source_md_path="a.md", pages=10,
            content_hash="h1", body_markdown="ข้อ 27", topics=["สัญญาและการบริหารสัญญา"],
            cites_clauses=["ข้อ 27"],
        )
        n_amend = Neuron(
            id="REG-2564-bbbbbbbb", uuid="bbbbbbbb-0000-0000-0000-000000000011",
            note_name="ระเบียบ ฉบับที่ 2 พ.ศ. 2564", title="ระเบียบ (ฉบับที่ 2) พ.ศ. 2564",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2021-03-01", year_be=2564, edition=2,
            source_url="", source_filename="", source_md_path="b.md", pages=2,
            content_hash="h2", body_markdown="แก้ไขข้อ 27", topics=["สัญญาและการบริหารสัญญา"],
            cites_clauses=["ข้อ 27"], amends=["REG-2560-aaaaaaaa"],
        )
        cir_old = Neuron(
            id="CIR-2562-cccccccc", uuid="cccccccc-0000-0000-0000-000000000012",
            note_name="ว 50 พ.ศ. 2562", title="ข้อหารือข้อ 27 พ.ศ. 2562",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ว 50", doc_date="2019-06-01", year_be=2562, edition=None,
            source_url="", source_filename="", source_md_path="c.md", pages=2,
            content_hash="h3", body_markdown="อ้างถึงข้อ 27", topics=["สัญญาและการบริหารสัญญา"],
            cites_clauses=["ข้อ 27"], related=["REG-2560-aaaaaaaa"],
        )
        cir_newer = Neuron(
            id="CIR-2568-dddddddd", uuid="dddddddd-0000-0000-0000-000000000013",
            note_name="ว 99 พ.ศ. 2568", title="ข้อหารือข้อ 27 พ.ศ. 2568",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ว 99", doc_date="2025-06-01", year_be=2568, edition=None,
            source_url="", source_filename="", source_md_path="d.md", pages=2,
            content_hash="h4", body_markdown="อ้างถึงข้อ 27", topics=["สัญญาและการบริหารสัญญา"],
            cites_clauses=["ข้อ 27"], related=["REG-2560-aaaaaaaa"],
        )

        # Snapshot 1: before amendment & override
        prev_graph = build_neuro_graph_json([n_law, cir_old, cir_newer])

        # Snapshot 2: add amendment + manual override on cir_old? Wait: test cascade first, then override on cir_newer!
        neurons = [n_law, n_amend, cir_old, cir_newer]
        resolve_bidirectional_synapses(neurons)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ov_path = root / "legal_overrides.yaml"
            ov_path.write_text(
                "overrides:\n"
                "  REG-2564-bbbbbbbb:\n"
                '    effective_date: "2564-03-19"\n'
                '    reason: "ยืนยันวันบังคับใช้ตามราชกิจจานุเบกษา"\n'
                "    amendment_details:\n"
                '      - "ข้อ 27 วรรคหก: ประชุมผ่านสื่ออิเล็กทรอนิกส์"\n',
                encoding="utf-8",
            )
            ov_count = apply_legal_overrides(neurons, ov_path)
            self.assertEqual(ov_count, 1)
            self.assertTrue(n_amend.override_applied)
            self.assertEqual(n_amend.effective_date, "2564-03-19")

            flagged = compute_cascade_stale_warnings(neurons)
            self.assertEqual(flagged, 1)
            # Older 2562 circular MUST get cascade warning; newer 2568 circular MUST NOT!
            self.assertEqual(len(cir_old.stale_warnings), 1)
            self.assertEqual(cir_old.stale_warnings[0]["changer_id"], "REG-2564-bbbbbbbb")
            self.assertEqual(len(cir_newer.stale_warnings), 0)

            curr_graph = build_neuro_graph_json(neurons)
            changelog_file = root / "legal_changelog.json"
            today_ev, hist = compute_and_record_changelog(prev_graph, curr_graph, changelog_file, "2026-12-23")
            ev_types = {e["event_type"] for e in today_ev}
            self.assertIn("status_changed", ev_types)
            self.assertIn("new_amendment", ev_types)
            self.assertIn("new_stale_warning", ev_types)

            # Re-running on same date must be 100% idempotent (no duplicate events)
            today_ev_2, _ = compute_and_record_changelog(prev_graph, curr_graph, changelog_file, "2026-12-23")
            self.assertEqual(len(today_ev_2), len(today_ev))

            # Verify vault renders Amendment Timeline, Cascade Warning, LEGAL_CHANGELOG, and Digest alert
            vault = root / "vault"
            write_vault(
                vault,
                neurons,
                curr_graph,
                daily_digest_ids=["REG-2564-bbbbbbbb"],
                digest_date="2026-12-23",
                changelog_history=hist,
                today_legal_events=today_ev,
            )
            law_md = (vault / n_law.vault_rel_path).read_text(encoding="utf-8")
            cir_md = (vault / cir_old.vault_rel_path).read_text(encoding="utf-8")
            changelog_md = (vault / "00_MOC" / "LEGAL_CHANGELOG.md").read_text(encoding="utf-8")
            digest_md = (vault / "99_System" / "Daily_Digest" / "2026-12-23.md").read_text(encoding="utf-8")

            self.assertIn("Amendment Timeline", law_md)
            self.assertIn("ข้อ 27 วรรคหก: ประชุมผ่านสื่ออิเล็กทรอนิกส์", law_md)
            self.assertIn("> [!CAUTION]", cir_md)
            self.assertIn("review/needs-check", cir_md)
            self.assertIn("LEGAL_CHANGELOG", changelog_md)
            self.assertIn("การเปลี่ยนแปลงสถานะกฎหมายวันนี้", digest_md)

    def test_ignore_and_redirect_override(self) -> None:
        from src.brain.graph import apply_ignore_and_redirect_overrides

        n_act = Neuron(
            id="ACT-2560-00000001", uuid="00000001-0000-0000-0000-000000000099",
            note_name="พ.ร.บ. 2560", title="พระราชบัญญัติ พ.ศ. 2560",
            category="พระราชบัญญัติ", doc_type="พ.ร.บ.", lang="th", status="active",
            doc_no="", doc_date="2017-02-24", year_be=2560, edition=1,
            source_url="", source_filename="", source_md_path="act.md", pages=30,
            content_hash="h0", body_markdown="มาตรา 5", topics=["วิธีเฉพาะเจาะจง"],
        )
        n_en = Neuron(
            id="MR-2560-3dc318be", uuid="3dc318be-0000-0000-0000-000000000099",
            note_name="Ministerial Regulation Budget", title="Ministerial Regulation Prescribing of Budget",
            category="กฎกระทรวง", doc_type="กฎกระทรวง", lang="en", status="active",
            doc_no="", doc_date="2017-08-23", year_be=2560, edition=1,
            source_url="", source_filename="", source_md_path="en.md", pages=2,
            content_hash="h1", body_markdown="Section 5", topics=["วิธีเฉพาะเจาะจง"],
            related=["MR-2569-5fa2c834"],
        )
        n_mr = Neuron(
            id="MR-2569-5fa2c834", uuid="5fa2c834-0000-0000-0000-000000000099",
            note_name="กฎกระทรวง พ.ศ. 2569", title="กฎกระทรวง พ.ศ. 2569",
            category="กฎกระทรวง", doc_type="กฎกระทรวง", lang="th", status="active",
            doc_no="", doc_date="2026-01-01", year_be=2569, edition=1,
            source_url="", source_filename="", source_md_path="mr.md", pages=2,
            content_hash="h2", body_markdown="มาตรา 5", topics=["วิธีเฉพาะเจาะจง"],
            cites_sections=["มาตรา 5"], related=["MR-2560-3dc318be"],
        )

        with tempfile.TemporaryDirectory() as td:
            ov = Path(td) / "legal_overrides.yaml"
            ov.write_text(
                "overrides:\n"
                "  MR-2560-3dc318be:\n"
                "    ignore: true\n"
                '    redirect_links_to: "ACT-2560-00000001"\n',
                encoding="utf-8",
            )
            kept, ignored_cnt = apply_ignore_and_redirect_overrides([n_act, n_en, n_mr], ov)
            self.assertEqual(ignored_cnt, 1)
            self.assertEqual([n.id for n in kept], ["ACT-2560-00000001", "MR-2569-5fa2c834"])
            resolve_bidirectional_synapses(kept)
            self.assertNotIn("MR-2560-3dc318be", n_mr.related)
            self.assertIn("ACT-2560-00000001", n_mr.related)
            self.assertIn("MR-2569-5fa2c834", n_act.related)

    def test_discover_deterministic_synapses(self) -> None:
        from src.brain.graph import discover_deterministic_synapses

        reg_base = Neuron(
            id="REG-2560-00000010", uuid="00000010-0000-0000-0000-000000000001",
            note_name="ระเบียบ 2560", title="ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2017-08-23", year_be=2560, edition=1,
            source_url="", source_filename="", source_md_path="r0.md", pages=72,
            content_hash="r0", body_markdown="ระเบียบกระทรวงการคลัง", topics=["แนวทางปฏิบัติและข้อหารือทั่วไป"],
        )
        reg_v2 = Neuron(
            id="REG-2564-00000011", uuid="00000011-0000-0000-0000-000000000002",
            note_name="ระเบียบ ฉ.2", title="ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ (ฉบับที่ 2) พ.ศ. 2564",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2021-03-19", year_be=2564, edition=2,
            source_url="", source_filename="", source_md_path="r2.md", pages=2,
            content_hash="r2", body_markdown="เพิ่มข้อ 27 วรรคหก", topics=["ระบบ_e-GP_และวิธีการทางอิเล็กทรอนิกส์"],
        )
        cir_a = Neuron(
            id="CIR-2561-00000012", uuid="00000012-0000-0000-0000-000000000003",
            note_name="ว 119", title="แนวทางปฏิบัติข้อ 168",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ที่ กค (กวจ) 0405.2/ว 119", doc_date="2018-03-01", year_be=2561, edition=None,
            source_url="", source_filename="", source_md_path="c1.md", pages=2,
            content_hash="c1", body_markdown="ตามระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างฯ ข้อ 168",
            topics=["สัญญาและการบริหารสัญญา"], cites_clauses=["ข้อ 168"],
        )
        cir_b = Neuron(
            id="CIR-2568-00000013", uuid="00000013-0000-0000-0000-000000000004",
            note_name="ว 500", title="แนวทางปฏิบัติใหม่ข้อ 168",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ที่ กค (กวจ) 0405.2/ว 500", doc_date="2025-05-01", year_be=2568, edition=None,
            source_url="", source_filename="", source_md_path="c2.md", pages=2,
            content_hash="c2", body_markdown="อ้างถึงหนังสือ ที่ กค (กวจ) 0405.2/ว 119 ลงวันที่ 1 มีนาคม 2561 และระเบียบกระทรวงการคลัง ข้อ 168",
            topics=["สัญญาและการบริหารสัญญา"], cites_clauses=["ข้อ 168"],
        )

        neurons = [reg_base, reg_v2, cir_a, cir_b]
        counts = discover_deterministic_synapses(neurons)
        resolve_bidirectional_synapses(neurons)

        self.assertGreaterEqual(counts["family_amends"], 1)
        self.assertGreaterEqual(counts["circular_citations"], 1)
        self.assertIn("REG-2564-00000011", reg_base.amended_by)
        self.assertEqual(reg_base.status, "amended")
        self.assertIn("CIR-2561-00000012", cir_b.related)
        self.assertIn("REG-2560-00000010", cir_a.related)

    def test_related_external_law_namespace_and_cross_citations(self) -> None:
        from src.brain.extractor import make_neuron_id
        from src.brain.graph import discover_deterministic_synapses
        from src.brain.vault_writer import _sec_note_name

        # 1. Related external law detection & isolated section namespace (zero collision with พ.ร.บ. 2560)
        ccc_title = "ประมวลกฎหมายแพ่งและพาณิชย์ - หนี้ เบี้ยปรับ และอายุความ (บรรพ 1-2)"
        ccc_type = detect_doc_type(ccc_title, "กฎหมายที่เกี่ยวข้อง")
        self.assertEqual(ccc_type, "กฎหมายที่เกี่ยวข้อง")
        self.assertEqual(make_neuron_id(ccc_type, 2468, "ccc00001-0000-0000-0000-000000000001"), "LAW-2468-ccc00001")

        ccc_body = "มาตรา 8 เหตุสุดวิสัย มาตรา 56 บุคคลไร้ความสามารถ มาตรา 193/30 อายุความสิบปี มาตรา 383 เบี้ยปรับสูงเกินส่วน"
        ccc_secs = extract_sections(ccc_body, doc_type=ccc_type, title=ccc_title, category="กฎหมายที่เกี่ยวข้อง")
        self.assertIn("ป.พ.พ. มาตรา 8", ccc_secs)
        self.assertIn("ป.พ.พ. มาตรา 56", ccc_secs)
        self.assertIn("ป.พ.พ. มาตรา 193/30", ccc_secs)
        self.assertIn("ป.พ.พ. มาตรา 383", ccc_secs)
        # MUST NOT collide with พ.ร.บ. 2560 section labels
        self.assertNotIn("มาตรา 56", ccc_secs)
        self.assertNotIn("มาตรา 8", ccc_secs)
        # Slash section filename must be filesystem-safe
        self.assertEqual(_sec_note_name("ป.พ.พ. มาตรา 193/30"), "ป.พ.พ._มาตรา_193-30")

        # 2. Procurement circular citing BOTH พ.ร.บ. 2560 and ป.พ.พ. extracts both cleanly without cross-pollution
        cir_body = (
            "ตามมาตรา 56 แห่งพระราชบัญญัติการจัดซื้อจัดจ้างฯ พ.ศ. 2560 และแนวทางการพิจารณางดหรือลดค่าปรับ "
            "ตามประมวลกฎหมายแพ่งและพาณิชย์ มาตรา 8 และมาตรา 383 รวมถึงมาตรา 193/30 แห่ง ป.พ.พ."
        )
        cir_secs = extract_sections(cir_body, doc_type="หนังสือเวียน", title="ซ้อมความเข้าใจเรื่องค่าปรับ")
        self.assertIn("มาตรา 56", cir_secs)
        self.assertNotIn("มาตรา 8", cir_secs)  # Masked because it belongs to ป.พ.พ.
        self.assertIn("ป.พ.พ. มาตรา 8", cir_secs)
        self.assertIn("ป.พ.พ. มาตรา 383", cir_secs)
        self.assertIn("ป.พ.พ. มาตรา 193/30", cir_secs)

        # 3. Cross-citation synapse discovery connects circular directly to matching ป.พ.พ. neuron
        ccc_neuron = Neuron(
            id="LAW-2468-ccc00001", uuid="ccc00001-0000-0000-0000-000000000001",
            note_name=ccc_title, title=ccc_title,
            category="กฎหมายที่เกี่ยวข้อง", doc_type="กฎหมายที่เกี่ยวข้อง", lang="th", status="active",
            doc_no="", doc_date="", year_be=2468, edition=None,
            source_url="", source_filename="", source_md_path="ccc.md", pages=10,
            content_hash="ccc1", body_markdown=ccc_body,
            cites_sections=ccc_secs, topics=["สัญญาและการบริหารสัญญา"],
        )
        cir_neuron = Neuron(
            id="CIR-2568-c0000099", uuid="c0000099-0000-0000-0000-000000000002",
            note_name="ว 999 ซ้อมความเข้าใจเรื่องค่าปรับ", title="ซ้อมความเข้าใจเรื่องค่าปรับ",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ว 999", doc_date="2025-06-01", year_be=2568, edition=None,
            source_url="", source_filename="", source_md_path="cir999.md", pages=3,
            content_hash="cir999", body_markdown=cir_body,
            cites_sections=cir_secs, topics=["สัญญาและการบริหารสัญญา"],
        )
        neurons = [ccc_neuron, cir_neuron]
        counts = discover_deterministic_synapses(neurons)
        resolve_bidirectional_synapses(neurons)
        self.assertGreaterEqual(counts["related_law_links"], 1)
        self.assertIn("LAW-2468-ccc00001", cir_neuron.related)
        self.assertIn("CIR-2568-c0000099", ccc_neuron.related)

        # 4. Graph JSON sorts พ.ร.บ. 2560 sections first and namespaced related-law sections cleanly after
        graph_data = build_neuro_graph_json(neurons)
        sec_keys = list(graph_data["hubs"]["sections"].keys())
        self.assertEqual(sec_keys[0], "มาตรา 56")
        self.assertIn("ป.พ.พ. มาตรา 193/30", sec_keys)
        self.assertIn("ป.พ.พ. มาตรา 383", sec_keys)

    def test_sync_github_brain_anti_shrink_guard(self) -> None:
        from scripts.sync_github_brain import _check_anti_shrink_guard

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote_dir = root / "remote"
            local_stale = root / "local_stale"
            local_missing_type = root / "local_missing_type"
            local_full = root / "local_full"
            for d in (remote_dir, local_stale, local_missing_type, local_full):
                (d / "99_System").mkdir(parents=True, exist_ok=True)

            remote_nodes = {f"N-{i}": {"doc_type": "หนังสือเวียน"} for i in range(10)}
            remote_nodes["LAW-1"] = {"doc_type": "กฎหมายที่เกี่ยวข้อง"}
            (remote_dir / "99_System" / "neuro_graph.json").write_text(
                json.dumps({"nodes": remote_nodes}), encoding="utf-8"
            )

            # Stale cache with fewer nodes -> must block
            stale_nodes = {f"N-{i}": {"doc_type": "หนังสือเวียน"} for i in range(6)}
            stale_nodes["LAW-1"] = {"doc_type": "กฎหมายที่เกี่ยวข้อง"}
            (local_stale / "99_System" / "neuro_graph.json").write_text(
                json.dumps({"nodes": stale_nodes}), encoding="utf-8"
            )
            err = _check_anti_shrink_guard(local_stale, remote_dir, force_shrink=False)
            self.assertIsNotNone(err)
            self.assertIn("SAFETY GUARD ABORTED PUSH", err or "")
            # Force override allows intentional shrink
            self.assertIsNone(_check_anti_shrink_guard(local_stale, remote_dir, force_shrink=True))

            # Same/larger node count but missing an entire doc_type -> must block
            missing_type_nodes = {f"N-{i}": {"doc_type": "หนังสือเวียน"} for i in range(12)}
            (local_missing_type / "99_System" / "neuro_graph.json").write_text(
                json.dumps({"nodes": missing_type_nodes}), encoding="utf-8"
            )
            err_type = _check_anti_shrink_guard(local_missing_type, remote_dir, force_shrink=False)
            self.assertIsNotNone(err_type)
            self.assertIn("กฎหมายที่เกี่ยวข้อง", err_type or "")

            # Superset with all doc_types -> must pass
            full_nodes = dict(remote_nodes)
            full_nodes["GUIDE-1"] = {"doc_type": "บทวิเคราะห์และคู่มือ"}
            (local_full / "99_System" / "neuro_graph.json").write_text(
                json.dumps({"nodes": full_nodes}), encoding="utf-8"
            )
            self.assertIsNone(_check_anti_shrink_guard(local_full, remote_dir, force_shrink=False))

    def test_single_fiscal_year_implicit_cancellation(self) -> None:
        from datetime import date
        from src.brain.graph import apply_fiscal_year_expiry_rules, extract_scoped_fiscal_year_be
        from src.brain.models import current_thai_fiscal_year_be

        # Thai fiscal year rolls over on Oct 1
        self.assertEqual(current_thai_fiscal_year_be(date(2026, 9, 30)), 2569)
        self.assertEqual(current_thai_fiscal_year_be(date(2026, 10, 1)), 2570)
        self.assertEqual(current_thai_fiscal_year_be(date(2026, 12, 25)), 2570)

        def _mk(nid: str, title: str, doc_date: str = "", year_be: int = 2560, body: str = "", doc_type: str = "หนังสือเวียน") -> Neuron:
            return Neuron(
                id=nid, uuid=f"00000000-0000-0000-0000-{nid[-12:]:0>12}",
                note_name=nid, title=title, category="เวียน_กวจ", doc_type=doc_type,
                lang="th", status="active", doc_no="", doc_date=doc_date, year_be=year_be,
                edition=None, source_url="", source_filename="", source_md_path="x.md",
                pages=1, content_hash=nid, body_markdown=body,
            )

        # 1. Explicit FY 2569 in title -> < 2570 -> implicitly cancelled
        n_2569 = _mk(
            "CIR-2569-00000001",
            "มาตรการเร่งรัดการใช้จ่ายเงินงบประมาณ ประจำปีงบประมาณ พ.ศ. 2569 (ใช้เฉพาะปี)",
            doc_date="2025-10-08", year_be=2569,
        )
        # 2. Title mentions ระเบียบฯ พ.ศ. 2560 AND ประจำปีงบประมาณ พ.ศ. 2566 -> extracts 2566 (< 2570)
        n_2566 = _mk(
            "CIR-2560-00000002",
            "ซ้อมความเข้าใจ... พ.ศ. 2560 กรณีการใช้งบประมาณรายจ่ายประจำปีงบประมาณ พ.ศ. 2566 ไปพลางก่อน (ใช้เฉพาะปี)",
            doc_date="2023-09-08", year_be=2560,
        )
        # 3. No year in title, Thai digits FY 2565 in body -> extracts 2565 (< 2570)
        n_body_2565 = _mk(
            "CIR-2565-00000003",
            "มาตรการเร่งรัดการเบิกจ่ายงบประมาณและการใช้จ่ายภาครัฐ (ใช้เฉพาะปี)",
            doc_date="2022-02-11", year_be=2565,
            body="มติ ครม. เรื่อง การติดตามเร่งรัดการเบิกจ่าย ประจำปีงบประมาณ พ.ศ. ๒๕๖๕",
        )
        # 4. No FY in title or body (even citing พ.ร.บ.วิธีการงบประมาณ พ.ศ. ๒๕๖๑) -> falls back to doc_date Thai FY (2019-11-22 -> FY 2563 < 2570)
        n_date_2563 = _mk(
            "CIR-2560-00000004",
            "การอนุมัติยกเว้น... พ.ศ. 2560 (ใช้เฉพาะปี)",
            doc_date="2019-11-22", year_be=2560,
            body="ตามพระราชบัญญัติวิธีการงบประมาณ พ.ศ. ๒๕๖๑ มาตรา ๑๒ หลักเกณฑ์การใช้งบประมาณรายจ่ายประจำปีงบประมาณ พ.ศ. .... ไปพลางก่อน",
        )
        # 5. FY 2570 circular issued early in Aug 2026 -> stays active!
        n_2570 = _mk(
            "CIR-2570-00000005",
            "มาตรการเร่งรัดการใช้จ่ายเงินงบประมาณ ประจำปีงบประมาณ พ.ศ. 2570 (ใช้เฉพาะปี)",
            doc_date="2026-08-20", year_be=2569,
        )
        # 6. Regular circular WITHOUT ใช้เฉพาะปี in title (even if body cites one) -> stays active!
        n_normal = _mk(
            "CIR-2565-00000006",
            "ซ้อมความเข้าใจแนวทางปฏิบัติการบริหารสัญญา",
            doc_date="2022-05-01", year_be=2565,
            body="อ้างถึง มาตรการเร่งรัดฯ ประจำปีงบประมาณ พ.ศ. 2565 (ใช้เฉพาะปี)",
        )

        self.assertEqual(extract_scoped_fiscal_year_be(n_2566.title, n_2566.doc_date, n_2566.body_markdown, n_2566.year_be), 2566)
        self.assertEqual(extract_scoped_fiscal_year_be(n_body_2565.title, n_body_2565.doc_date, n_body_2565.body_markdown, n_body_2565.year_be), 2565)
        self.assertEqual(extract_scoped_fiscal_year_be(n_date_2563.title, n_date_2563.doc_date, n_date_2563.body_markdown, n_date_2563.year_be), 2563)
        self.assertEqual(extract_scoped_fiscal_year_be(n_2570.title, n_2570.doc_date, n_2570.body_markdown, n_2570.year_be), 2570)

        expired = apply_fiscal_year_expiry_rules(
            [n_2569, n_2566, n_body_2565, n_date_2563, n_2570, n_normal],
            cutoff_fiscal_year_be=2570,
        )
        self.assertEqual(expired, 4)
        for expired_n in (n_2569, n_2566, n_body_2565, n_date_2563):
            self.assertEqual(expired_n.status, "cancelled")
            self.assertIn("ยกเลิกโดยปริยาย", expired_n.cancelled_reason)
        self.assertEqual(n_2570.status, "active")
        self.assertEqual(n_normal.status, "active")

    def test_ignore_english_translations_auto_filter(self) -> None:
        from src.brain.graph import apply_ignore_and_redirect_overrides

        n_th = Neuron(
            id="ACT-2560-11111111", uuid="11111111-0000-0000-0000-000000000001",
            note_name="พ.ร.บ. 2560", title="พระราชบัญญัติการจัดซื้อจัดจ้างฯ พ.ศ. 2560",
            category="พระราชบัญญัติ", doc_type="พ.ร.บ.", lang="th", status="active",
            doc_no="", doc_date="", year_be=2560, edition=None, source_url="",
            source_filename="", source_md_path="th.md", pages=10, content_hash="th1", body_markdown="มาตรา 56",
        )
        n_en = Neuron(
            id="ACT-2560-22222222", uuid="22222222-0000-0000-0000-000000000002",
            note_name="Public Procurement Act EN", title="PUBLIC PROCUREMENT ACT B.E. 2560 - Tentative Translation",
            category="พระราชบัญญัติ", doc_type="พ.ร.บ.", lang="en", status="active",
            doc_no="", doc_date="", year_be=2560, edition=None, source_url="",
            source_filename="", source_md_path="en.md", pages=10, content_hash="en1", body_markdown="Section 56",
        )
        kept, ignored_cnt = apply_ignore_and_redirect_overrides(
            [n_th, n_en],
            overrides_file=None,
            ignore_english_translations=True,
        )
        self.assertEqual(ignored_cnt, 1)
        self.assertEqual([n.id for n in kept], ["ACT-2560-11111111"])

    def test_expanded_deterministic_synapse_discovery(self) -> None:
        from src.brain.graph import discover_deterministic_synapses, resolve_bidirectional_synapses

        law_budget = Neuron(
            id="LAW-2561-11111111", uuid="11111111-1111-1111-1111-111111111111",
            note_name="พ.ร.บ.วินัยการเงินฯ 2561", title="พระราชบัญญัติวินัยการเงินการคลังของรัฐ พ.ศ. 2561",
            category="กฎหมายที่เกี่ยวข้อง", doc_type="กฎหมายที่เกี่ยวข้อง", lang="th", status="active",
            doc_no="", doc_date="2018-04-19", year_be=2561, edition=None, source_url="",
            source_filename="", source_md_path="f1.md", pages=10, content_hash="h1",
            body_markdown="มาตรา 39 และมาตรา 61", cites_sections=["พ.ร.บ.วินัยการเงินฯ มาตรา 39"],
            topics=["วงเงินจัดซื้อจัดจ้าง"],
        )
        law_saraban = Neuron(
            id="LAW-2526-22222222", uuid="22222222-2222-2222-2222-222222222222",
            note_name="ระเบียบงานสารบรรณ 2526", title="ระเบียบสำนักนายกรัฐมนตรีว่าด้วยงานสารบรรณ พ.ศ. 2526",
            category="กฎหมายที่เกี่ยวข้อง", doc_type="กฎหมายที่เกี่ยวข้อง", lang="th", status="active",
            doc_no="", doc_date="1983-01-01", year_be=2526, edition=1, source_url="",
            source_filename="", source_md_path="f2.md", pages=10, content_hash="h2",
            body_markdown="ข้อ 1", topics=["แนวทางปฏิบัติและข้อหารือทั่วไป"],
        )
        law_disburse = Neuron(
            id="LAW-2562-33333333", uuid="33333333-3333-3333-3333-333333333333",
            note_name="ระเบียบเบิกเงินจากคลัง 2562", title="ระเบียบกระทรวงการคลังว่าด้วยการเบิกเงินจากคลัง พ.ศ. 2562",
            category="กฎหมายที่เกี่ยวข้อง", doc_type="กฎหมายที่เกี่ยวข้อง", lang="th", status="active",
            doc_no="", doc_date="2019-01-01", year_be=2562, edition=1, source_url="",
            source_filename="", source_md_path="f3.md", pages=10, content_hash="h3",
            body_markdown="อาศัยอำนาจตามความในพระราชบัญญัติวินัยการเงินการคลังของรัฐ พ.ศ. 2561",
            topics=["วงเงินจัดซื้อจัดจ้าง"],
        )
        cir_a = Neuron(
            id="CIR-2567-44444444", uuid="44444444-4444-4444-4444-444444444444",
            note_name="ว 101", title="ซ้อมความเข้าใจการใช้ลายมือชื่ออิเล็กทรอนิกส์",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ว 101", doc_date="2024-01-01", year_be=2567, edition=None, source_url="",
            source_filename="", source_md_path="f4.md", pages=2, content_hash="h4",
            body_markdown="ให้ปฏิบัติตามระเบียบสำนักนายกรัฐมนตรีว่าด้วยงานสารบรรณ และมาตรา 97 แห่ง พ.ร.บ. 2560",
            cites_sections=["มาตรา 97"], topics=["สัญญาและการบริหารสัญญา"],
        )
        cir_b = Neuron(
            id="CIR-2568-55555555", uuid="55555555-5555-5555-5555-555555555555",
            note_name="ว 202", title="แนวทางการแก้ไขสัญญาตามมาตรา 97",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="ว 202", doc_date="2025-01-01", year_be=2568, edition=None, source_url="",
            source_filename="", source_md_path="f5.md", pages=2, content_hash="h5",
            body_markdown="การแก้ไขสัญญาตามมาตรา 97",
            cites_sections=["มาตรา 97"], topics=["สัญญาและการบริหารสัญญา"],
        )

        neurons = [law_budget, law_saraban, law_disburse, cir_a, cir_b]
        counts = discover_deterministic_synapses(neurons)
        resolve_bidirectional_synapses(neurons)

        self.assertGreaterEqual(counts["sibling_section_links"], 1)
        self.assertIn("CIR-2568-55555555", cir_a.related)
        self.assertIn("LAW-2526-22222222", cir_a.related)
        self.assertIn("LAW-2561-11111111", law_disburse.related)

    def test_appeal_case_law_classification_and_auto_linking(self) -> None:
        from src.brain.extractor import detect_doc_type, extract_year_be, make_neuron_id
        from src.brain.graph import discover_deterministic_synapses, resolve_bidirectional_synapses

        # Even when an appeal title cites กค (กวจ) 0405.2/ว 214, it must be classified as คำวินิจฉัยอุทธรณ์ (APL-)
        title_with_wo = "แจ้งผลการพิจารณาอุทธรณ์ (TOR , การพิจารณาผล , อื่น ๆ กค (กวจ) 0405.2/ว 214 / ฟังขึ้น / การจัดซื้อ)"
        self.assertEqual(detect_doc_type(title_with_wo, "การอุทธรณ์_จัดซื้อ"), "คำวินิจฉัยอุทธรณ์")
        self.assertEqual(
            detect_doc_type("จ้งผลการพิจารณาอุทธรณ์ (การพิจารณาผล / ไม่มีเหตุผลฯ / การจัดซื้อ)", "การอุทธรณ์_จัดซื้อ"),
            "คำวินิจฉัยอุทธรณ์",
        )
        # Non-appeal circular about appeals must stay หนังสือเวียน
        self.assertEqual(detect_doc_type("แนวทางปฏิบัติการอุทธรณ์ผ่านระบบอิเล็กทรอนิกส์", "เวียน_กวจ"), "หนังสือเวียน")

        # True ruling year must come from doc_date when prefer_doc_date=True (ignoring พ.ศ. 2560 in body)
        yr = extract_year_be(title_with_wo, "2025-08-06", "ตาม พ.ร.บ. จัดซื้อจัดจ้างฯ พ.ศ. 2560 มาตรา 119", prefer_doc_date=True)
        self.assertEqual(yr, 2568)
        self.assertTrue(make_neuron_id("คำวินิจฉัยอุทธรณ์", yr, "abcd1234-0000-0000-0000-000000000000").startswith("APL-2568-"))

        act = Neuron(
            id="ACT-2560-aaaaaaaa", uuid="aaaaaaaa-0000-0000-0000-000000000000",
            note_name="พ.ร.บ. 2560", title="พระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560",
            category="พระราชบัญญัติ", doc_type="พ.ร.บ.", lang="th", status="active",
            doc_no="", doc_date="2017-02-24", year_be=2560, edition=1, source_url="",
            source_filename="", source_md_path="act.md", pages=30, content_hash="ha",
            body_markdown="มาตรา 114 มาตรา 119", topics=["การอุทธรณ์และร้องเรียน"],
        )
        guide = Neuron(
            id="GUIDE-APPEAL-CASELAW-2569", uuid="guide-appeal-caselaw-2569",
            note_name="แนวคำวินิจฉัยอุทธรณ์", title="แนวคำวินิจฉัยอุทธรณ์การจัดซื้อจัดจ้างภาครัฐ",
            category="02_บทวิเคราะห์และคู่มือ", doc_type="บทวิเคราะห์และคู่มือ", lang="th", status="active",
            doc_no="", doc_date="2026-12-26", year_be=2569, edition=None, source_url="",
            source_filename="", source_md_path="g.md", pages=5, content_hash="hg",
            body_markdown="สรุปแนววินิจฉัยอุทธรณ์", topics=["การอุทธรณ์และร้องเรียน"],
        )
        cir_214 = Neuron(
            id="CIR-2563-bbbbbbbb", uuid="bbbbbbbb-0000-0000-0000-000000000000",
            note_name="ว 214", title="แนวทางปฏิบัติกรณีการกำหนดสิ่งที่ไม่ใช่สาระสำคัญ",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="active",
            doc_no="กค (กวจ) 0405.2/ว 214", doc_date="2020-05-18", year_be=2563, edition=None, source_url="",
            source_filename="", source_md_path="c214.md", pages=4, content_hash="hc",
            body_markdown="สิ่งที่ไม่ใช่สาระสำคัญ", topics=["วิธีคัดเลือกและเชิญชวนทั่วไป"],
        )
        appeal = Neuron(
            id="APL-2568-cccccccc", uuid="cccccccc-0000-0000-0000-000000000000",
            note_name="อุทธรณ์ ล็อกสเปค", title="แจ้งผลการพิจารณาอุทธรณ์ (TOR , การพิจารณาผล , ล็อกสเปค / ฟังขึ้น / การจัดซื้อ)",
            category="การอุทธรณ์_จัดซื้อ", doc_type="คำวินิจฉัยอุทธรณ์", lang="th", status="active",
            doc_no="กค (กอร) 0405.5/31392", doc_date="2025-08-06", year_be=2568, edition=None, source_url="",
            source_filename="", source_md_path="ap.md", pages=3, content_hash="hap",
            body_markdown="พิจารณาตามมาตรา 119 วรรคสอง และมาตรา 9 แห่ง พ.ร.บ. 2560",
            cites_sections=["มาตรา 9", "มาตรา 119"], topics=["การอุทธรณ์และร้องเรียน"],
        )

        neurons = [act, guide, cir_214, appeal]
        counts = discover_deterministic_synapses(neurons)
        resolve_bidirectional_synapses(neurons)

        self.assertGreaterEqual(counts["appeal_case_links"], 3)
        self.assertIn("GUIDE-APPEAL-CASELAW-2569", appeal.related)
        self.assertIn("ACT-2560-aaaaaaaa", appeal.related)
        self.assertIn("CIR-2563-bbbbbbbb", appeal.related)


class TestConsultationLayerAndRadar(unittest.TestCase):
    def test_detect_doc_type_consultation_vs_circular(self) -> None:
        from src.brain.extractor import detect_doc_type, extract_year_be, make_neuron_id

        self.assertEqual(
            detect_doc_type("ข้อหารือแนวทางการสืบราคาโดยวิธีเฉพาะเจาะจง", "ข้อหารือ_กวจ"),
            "ข้อหารือ กวจ.",
        )
        # Circular letter mentioning "ข้อหารือ" must stay หนังสือเวียน
        self.assertEqual(
            detect_doc_type("กค (กวจ) 0405.2/ว 999 ซักซ้อมความเข้าใจข้อหารือ", "เวียน_กวจ"),
            "หนังสือเวียน",
        )
        yr = extract_year_be("ข้อหารือตาม พ.ร.บ. 2560", "2024-03-15", "พ.ร.บ. พ.ศ. 2560 มาตรา 56", prefer_doc_date=True)
        self.assertEqual(yr, 2567)
        self.assertTrue(make_neuron_id("ข้อหารือ กวจ.", yr, "11112222-0000-0000-0000-000000000000").startswith("CON-2567-"))

    def test_layer7_links_and_auto_staleness_radar_severity(self) -> None:
        from src.brain.graph import compute_cascade_stale_warnings, discover_deterministic_synapses, resolve_bidirectional_synapses

        act = Neuron(
            id="ACT-2560-aaaaaaaa", uuid="aaaaaaaa-0000-0000-0000-000000000000",
            note_name="พ.ร.บ. 2560", title="พระราชบัญญัติการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560",
            category="พระราชบัญญัติ", doc_type="พ.ร.บ.", lang="th", status="active",
            doc_no="", doc_date="2017-02-24", year_be=2560, edition=1, source_url="",
            source_filename="", source_md_path="act.md", pages=30, content_hash="ha",
            body_markdown="มาตรา 56", topics=["วิธีเฉพาะเจาะจง"],
        )
        reg = Neuron(
            id="REG-2560-bbbbbbbb", uuid="bbbbbbbb-0000-0000-0000-000000000000",
            note_name="ระเบียบ 2560", title="ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2017-08-23", year_be=2560, edition=1, source_url="",
            source_filename="", source_md_path="reg.md", pages=40, content_hash="hb",
            body_markdown="ข้อ 183", cites_clauses=["ข้อ 183"], topics=["สัญญาและการบริหารสัญญา"],
        )
        reg_am = Neuron(
            id="REG-2569-cccccccc", uuid="cccccccc-0000-0000-0000-000000000000",
            note_name="ระเบียบ ฉบับที่ 3", title="ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ (ฉบับที่ 3) พ.ศ. 2569",
            category="ระเบียบ", doc_type="ระเบียบ", lang="th", status="active",
            doc_no="", doc_date="2026-02-01", year_be=2569, edition=3, source_url="",
            source_filename="", source_md_path="reg3.md", pages=5, content_hash="hc",
            body_markdown="แก้ไขข้อ 183", cites_clauses=["ข้อ 183"], topics=["สัญญาและการบริหารสัญญา"],
            amends=["REG-2560-bbbbbbbb"],
        )
        dead_circ = Neuron(
            id="CIR-2563-dddddddd", uuid="dddddddd-0000-0000-0000-000000000000",
            note_name="ว 693", title="มาตรการให้ความช่วยเหลือช่วงโควิด",
            category="เวียน_กวจ", doc_type="หนังสือเวียน", lang="th", status="cancelled",
            doc_no="กค (กวจ) 0405.2/ว 693", doc_date="2020-12-01", year_be=2563, edition=None, source_url="",
            source_filename="", source_md_path="c693.md", pages=2, content_hash="hd",
            body_markdown="ค่าปรับร้อยละ 0", topics=["สัญญาและการบริหารสัญญา"],
        )
        guide_contract = Neuron(
            id="GUIDE-CONTRACT-INSPECTION-2569", uuid="guide-contract",
            note_name="คู่มือตรวจรับ", title="การบริหารสัญญาและการตรวจรับพัสดุภาครัฐ",
            category="02_บทวิเคราะห์และคู่มือ", doc_type="บทวิเคราะห์และคู่มือ", lang="th", status="active",
            doc_no="", doc_date="2026-01-01", year_be=2569, edition=None, source_url="",
            source_filename="", source_md_path="g.md", pages=5, content_hash="hg",
            body_markdown="ตรวจรับ ค่าปรับ", topics=["สัญญาและการบริหารสัญญา"],
        )
        con_crit = Neuron(
            id="CON-2564-eeeeeeee", uuid="eeeeeeee-0000-0000-0000-000000000000",
            note_name="ข้อหารือโควิด", title="ข้อหารือการคิดค่าปรับเป็นอัตราร้อยละ 0 ตาม ว 693",
            category="ข้อหารือ_กวจ", doc_type="ข้อหารือ กวจ.", lang="th", status="active",
            doc_no="กค (กวจ) 0405.2/11111", doc_date="2021-04-01", year_be=2564, edition=None, source_url="",
            source_filename="", source_md_path="con1.md", pages=2, content_hash="he",
            body_markdown="อ้างถึง ว 693 และข้อ 183 ระเบียบกระทรวงการคลังฯ",
            cites_clauses=["ข้อ 183"], cites_circulars=["ว 693"], topics=["สัญญาและการบริหารสัญญา"],
        )
        con_2535 = Neuron(
            id="CON-2569-ffffffff", uuid="ffffffff-0000-0000-0000-000000000000",
            note_name="ข้อหารือ 2535", title="ข้อหารือตามระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ พ.ศ. 2535",
            category="ข้อหารือ_กวจ", doc_type="ข้อหารือ กวจ.", lang="th", status="active",
            doc_no="กค (กวจ) 0405.3/15390", doc_date="2026-04-29", year_be=2569, edition=None, source_url="",
            source_filename="", source_md_path="con2.md", pages=2, content_hash="hf",
            body_markdown="พิจารณาตามระเบียบสำนักนายกรัฐมนตรีว่าด้วยการพัสดุ พ.ศ. 2535",
            topics=["สัญญาและการบริหารสัญญา"],
        )

        neurons = [act, reg, reg_am, dead_circ, guide_contract, con_crit, con_2535]
        counts = discover_deterministic_synapses(neurons)
        resolve_bidirectional_synapses(neurons)
        flagged = compute_cascade_stale_warnings(neurons)

        self.assertGreaterEqual(counts["consultation_links"], 2)
        self.assertIn("GUIDE-CONTRACT-INSPECTION-2569", con_crit.related)
        self.assertEqual(flagged, 2)

        severities_crit = {w.get("severity") for w in con_crit.stale_warnings}
        self.assertIn("critical", severities_crit)
        self.assertIn("warning", severities_crit)
        reasons_2535 = " ".join(w.get("reason", "") for w in con_2535.stale_warnings)
        self.assertIn("2535", reasons_2535)
        self.assertTrue(any(w.get("severity") == "critical" for w in con_2535.stale_warnings))

    def test_web_scanner_contains_consultation_state9_layer(self) -> None:
        from src.brain.web_scanner import _SCANNER_HTML_TEMPLATE

        self.assertIn('id="toggleConsultPill"', _SCANNER_HTML_TEMPLATE)
        self.assertIn("showConsultations = false", _SCANNER_HTML_TEMPLATE)
        self.assertIn("v_state > 7.5 && v_state < 8.5", _SCANNER_HTML_TEMPLATE)
        self.assertIn("v_state > 8.5", _SCANNER_HTML_TEMPLATE)
        self.assertIn("stateVal = 9.0", _SCANNER_HTML_TEMPLATE)
        self.assertIn("R_CON = 294", _SCANNER_HTML_TEMPLATE)

    def test_load_neurons_skips_triage_and_hidden_subdirs(self) -> None:
        from src.brain.graph import load_neurons_from_project
        from src.brain.models import BrainConfig

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out_dir = root / "output"
            (out_dir / "เวียน_กวจ").mkdir(parents=True)
            (out_dir / "_triage").mkdir(parents=True)
            (out_dir / ".hidden").mkdir(parents=True)

            (out_dir / "เวียน_กวจ" / "doc1.md").write_text(
                "---\nuuid: 11111111-1111-1111-1111-111111111111\ntitle: กค 0405.2/ว 100 ทดสอบ\ncategory: เวียน_กวจ\ndoc_date: 2025-01-10\n---\nเนื้อหาทดสอบ\n",
                encoding="utf-8",
            )
            (out_dir / "_triage" / "TYPHOON_PRESCOUT_REPORT.md").write_text(
                "# Report\nควรข้ามไม่โหลดเป็นนิวรอน\n",
                encoding="utf-8",
            )
            (out_dir / ".hidden" / "scratch.md").write_text(
                "# Hidden\nควรข้าม\n",
                encoding="utf-8",
            )

            cfg = BrainConfig(
                project_root=root,
                output_dir=out_dir,
                state_file=root / "state" / "processed.json",
                vault_dir=root / "vault",
                enrichment_cache_file=root / "state" / "brain_enrichment.json",
            )
            loaded = load_neurons_from_project(cfg)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].uuid, "11111111-1111-1111-1111-111111111111")

    def test_seedhost_typhoon_scout_rules_only_writes_triage_without_mutating_cache(self) -> None:
        import json
        from scripts.seedhost_typhoon_scout import main as scout_main

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_dir = root / "src_docs"
            out_triage = root / "triage_out"
            (src_dir / "เวียน_กวจ").mkdir(parents=True)
            (src_dir / "เวียน_กวจ" / "doc1.md").write_text(
                "---\nuuid: 22222222-2222-2222-2222-222222222222\ntitle: กค 0405.2/ว 200 แนวทางการบริหารสัญญา\ncategory: เวียน_กวจ\ndoc_date: 2025-05-01\n---\nเนื้อหาเรื่องค่าปรับและสัญญา มาตรา 97\n",
                encoding="utf-8",
            )

            enrich_file = Path("state/brain_enrichment.json")
            before_bytes = enrich_file.read_bytes() if enrich_file.exists() else None
            rc = scout_main(
                [
                    "--rules-only",
                    "--output-dir",
                    str(src_dir),
                    "--out-dir",
                    str(out_triage),
                    "--limit",
                    "3",
                ]
            )
            after_bytes = enrich_file.read_bytes() if enrich_file.exists() else None
            self.assertEqual(rc, 0)
            self.assertEqual(before_bytes, after_bytes)
            json_file = out_triage / "typhoon_prescout.json"
            md_file = out_triage / "TYPHOON_PRESCOUT_REPORT.md"
            self.assertTrue(json_file.exists())
            self.assertTrue(md_file.exists())
            data = json.loads(json_file.read_text(encoding="utf-8"))
            self.assertIn("22222222-2222-2222-2222-222222222222", data.get("entries", {}))
            self.assertIn("TYPHOON_PRESCOUT_REPORT", md_file.read_text(encoding="utf-8"))

    def test_circular_year_be_prefers_doc_date_and_override_uuid_suffix_fallback(self) -> None:
        from src.brain.graph import apply_legal_overrides, load_neurons_from_project
        from src.brain.models import BrainConfig

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            circ_dir = root / "output" / "เวียน_กวจ"
            reg_dir = root / "output" / "ระเบียบ"
            circ_dir.mkdir(parents=True)
            reg_dir.mkdir(parents=True)

            (circ_dir / "v350.md").write_text(
                "---\n"
                "uuid: 081da21d-a206-4d06-a6de-f820abc1efda\n"
                "title: ซ้อมความเข้าใจการปฏิบัติตามระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560 ข้อ 56 วรรคหนึ่ง\n"
                "category: เวียน_กวจ\n"
                "doc_no: ด่วนที่สุด ที่ กค (กวจ) 0405.3/ว350\n"
                "doc_date: '2019-07-23'\n"
                "---\n# ว 350\n23 กรกฎาคม 2562\n",
                encoding="utf-8",
            )
            (reg_dir / "reg2560.md").write_text(
                "---\n"
                "uuid: 04245445-1111-2222-3333-444444444444\n"
                "title: ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐ พ.ศ. 2560\n"
                "category: ระเบียบ\n"
                "doc_date: '2018-01-15'\n"
                "---\n# ระเบียบ 2560\n",
                encoding="utf-8",
            )

            cfg = BrainConfig(
                project_root=root,
                output_dir=root / "output",
                vault_dir=root / "vault",
                state_file=root / "state" / "processed.json",
                enrichment_cache_file=root / "state" / "brain_enrichment.json",
            )
            neurons = load_neurons_from_project(cfg)
            by_uuid = {n.uuid: n for n in neurons}

            v350 = by_uuid["081da21d-a206-4d06-a6de-f820abc1efda"]
            reg = by_uuid["04245445-1111-2222-3333-444444444444"]
            self.assertEqual(v350.year_be, 2562)
            self.assertEqual(v350.id, "CIR-2562-081da21d")
            self.assertEqual(reg.year_be, 2560)

            ov_file = root / "legal_overrides.yaml"
            ov_file.write_text(
                "overrides:\n"
                "  CIR-2560-081da21d:\n"
                "    status: active\n"
                "    reason: 'UUID suffix fallback test'\n",
                encoding="utf-8",
            )
            applied = apply_legal_overrides(neurons, ov_file)
            self.assertEqual(applied, 1)
            self.assertTrue(v350.override_applied)


if __name__ == "__main__":
    unittest.main()
