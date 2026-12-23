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


if __name__ == "__main__":
    unittest.main()
