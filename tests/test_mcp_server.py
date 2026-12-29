"""Tests for the Neuro-Link Legal Brain Dual-mode MCP Server."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from mcp_server.brain_store import (
    BrainStore,
    normalize_clause_query,
    normalize_compact,
    normalize_section_query,
    normalize_text,
)
from mcp_server.server import build_http_app, create_mcp_server

REPO_ROOT = Path(__file__).resolve().parent.parent
LIVE_BRAIN_DIR = REPO_ROOT.parent / "gprocurement-brain"
HAS_LIVE_BRAIN = (LIVE_BRAIN_DIR / "99_System" / "neuro_graph.json").is_file()


@pytest.fixture
def sample_brain(tmp_path: Path) -> Path:
    """Create a minimal synthetic brain vault for deterministic unit tests."""
    sys_dir = tmp_path / "99_System"
    sys_dir.mkdir(parents=True)
    doc_dir = tmp_path / "01_เอกสาร" / "เวียน_กวจ"
    doc_dir.mkdir(parents=True)
    guide_dir = tmp_path / "02_บทวิเคราะห์และคู่มือ"
    guide_dir.mkdir(parents=True)
    moc_dir = tmp_path / "00_MOC"
    moc_dir.mkdir(parents=True)

    (doc_dir / "doc_v271.md").write_text(
        "# แบบประกาศ e-bidding ว 271\n\nเนื้อหารายละเอียดแบบประกาศและเอกสารประกวดราคา " + ("ก" * 800),
        encoding="utf-8",
    )
    (doc_dir / "doc_v578.md").write_text(
        "# แนวทางปฏิบัติการขายเอกสาร e-bidding\n\nแก้ไขเพิ่มเติม ว 271 และยกเว้นข้อ 43",
        encoding="utf-8",
    )
    (doc_dir / "doc_old.md").write_text(
        "# มาตรการเร่งรัดปี 2568 (ยกเลิก)\n\nสิ้นผลใช้บังคับแล้ว",
        encoding="utf-8",
    )
    (guide_dir / "guide_contract.md").write_text(
        "# คู่มือการบริหารสัญญาและการตรวจรับพัสดุ\n\nสรุปหลักเกณฑ์ ม.97-103 และค่าปรับ",
        encoding="utf-8",
    )
    (moc_dir / "LEGAL_CHANGELOG.md").write_text(
        "| วันที่ | เหตุการณ์ | เอกสาร | รายละเอียด |\n"
        "|---|---|---|---|\n"
        "| `2026-12-25` | 🔄 เปลี่ยนสถานะ | [[doc_old]] | ยกเลิกโดยปริยาย |\n",
        encoding="utf-8",
    )

    graph = {
        "version": 2,
        "built_at": "2026-12-27T16:36:51+00:00",
        "meta": {},
        "hubs": {
            "sections": {
                "มาตรา 56": {"active": ["CIR-2568-69a11f1d"], "inactive": ["CIR-2568-old00001"]},
                "มาตรา 97": {"active": ["GUIDE-CONTRACT-2569"], "inactive": []},
            },
            "topics": {
                "การประกวดราคาอิเล็กทรอนิกส์ (e-bidding)": {
                    "active": ["CIR-2568-69a11f1d", "CIR-2569-57821ff4"],
                    "inactive": [],
                },
                "สัญญาและการบริหารสัญญา": {
                    "active": ["GUIDE-CONTRACT-2569"],
                    "inactive": [],
                },
            },
            "years": {},
        },
        "chains": {"amendments": [{"base_id": "CIR-2568-69a11f1d"}], "supersessions": []},
        "health": {},
        "nodes": {
            "CIR-2568-69a11f1d": {
                "id": "CIR-2568-69a11f1d",
                "uuid": "69a11f1d-7717-45aa-a2b0-f45ac8deb883",
                "note_name": "แบบประกาศ e-bidding [69a11f]",
                "title": "การกำหนดแบบประกาศและเอกสารเชิญชวนวิธี e-bidding",
                "vault_path": "01_เอกสาร/เวียน_กวจ/doc_v271.md",
                "category": "เวียน_กวจ",
                "doc_type": "หนังสือเวียน",
                "status": "amended",
                "doc_no": "ด่วนที่สุด ที่ กค (กวจ) 0405.3/ว 271",
                "doc_date": "2025-04-25",
                "effective_date": "",
                "year_be": 2568,
                "summary_1line": "กำหนดแบบประกาศและเอกสารเชิญชวน e-bidding",
                "key_points": ["ใช้กับ e-bidding งานซื้อ งานจ้าง และก่อสร้าง"],
                "practical_notes": [],
                "topics": ["การประกวดราคาอิเล็กทรอนิกส์ (e-bidding)"],
                "cites_sections": ["มาตรา 56"],
                "cites_clauses": ["ข้อ 43"],
                "cites_circulars": [],
                "amends": [],
                "amended_by": ["CIR-2569-57821ff4"],
                "amendment_details": [],
                "supersedes": [],
                "superseded_by": [],
                "related": ["GUIDE-CONTRACT-2569"],
                "source_url": "https://example.com/v271.pdf",
                "stale_warnings": [],
            },
            "CIR-2569-57821ff4": {
                "id": "CIR-2569-57821ff4",
                "uuid": "57821ff4-1111-2222-3333-444444444444",
                "note_name": "ขายเอกสาร e-bidding [57821f]",
                "title": "แนวทางปฏิบัติเกี่ยวกับการขายและการคืนเงินค่าซื้อเอกสาร e-bidding",
                "vault_path": "01_เอกสาร/เวียน_กวจ/doc_v578.md",
                "category": "เวียน_กวจ",
                "doc_type": "หนังสือเวียน",
                "status": "active",
                "doc_no": "ที่ กค (กวจ) 0405.2/ว 578",
                "doc_date": "2026-07-01",
                "effective_date": "2569-07-16",
                "year_be": 2569,
                "summary_1line": "แก้ไขเพิ่มเติมแบบประกาศตาม ว 271",
                "key_points": [],
                "practical_notes": [],
                "topics": ["การประกวดราคาอิเล็กทรอนิกส์ (e-bidding)"],
                "cites_sections": [],
                "cites_clauses": ["ข้อ 43", "ข้อ 49"],
                "cites_circulars": ["ว 271"],
                "amends": ["CIR-2568-69a11f1d"],
                "amended_by": [],
                "amendment_details": ["แก้ไขเงื่อนไขใน ว 271"],
                "supersedes": [],
                "superseded_by": [],
                "related": [],
                "source_url": "https://example.com/v578.pdf",
                "stale_warnings": [],
            },
            "CIR-2568-old00001": {
                "id": "CIR-2568-old00001",
                "uuid": "old00001-0000-0000-0000-000000000000",
                "note_name": "มาตรการเร่งรัด 2568",
                "title": "มาตรการเร่งรัดการใช้จ่ายงบประมาณ ประจำปีงบประมาณ พ.ศ. 2568",
                "vault_path": "01_เอกสาร/เวียน_กวจ/doc_old.md",
                "category": "เวียน_กวจ",
                "doc_type": "หนังสือเวียน",
                "status": "cancelled",
                "doc_no": "ที่ กค 0405.4/ว 999",
                "doc_date": "2024-10-01",
                "effective_date": "",
                "year_be": 2568,
                "summary_1line": "มาตรการเฉพาะปีงบประมาณ 2568",
                "cancelled_reason": "สิ้นผลใช้บังคับเมื่อสิ้นปีงบประมาณ พ.ศ. 2568",
                "topics": [],
                "cites_sections": ["มาตรา 56"],
                "cites_clauses": [],
                "cites_circulars": [],
                "amends": [],
                "amended_by": [],
                "amendment_details": [],
                "supersedes": [],
                "superseded_by": [],
                "related": [],
                "source_url": "",
                "stale_warnings": [],
            },
            "GUIDE-CONTRACT-2569": {
                "id": "GUIDE-CONTRACT-2569",
                "uuid": "guide-contract-2569",
                "note_name": "คู่มือบริหารสัญญา",
                "title": "การบริหารสัญญาและการตรวจรับพัสดุภาครัฐ",
                "vault_path": "02_บทวิเคราะห์และคู่มือ/guide_contract.md",
                "category": "02_บทวิเคราะห์และคู่มือ",
                "doc_type": "บทวิเคราะห์และคู่มือ",
                "status": "active",
                "doc_no": "",
                "doc_date": "2026-12-25",
                "effective_date": "",
                "year_be": 2569,
                "summary_1line": "คู่มือบริหารสัญญาและตรวจรับพัสดุครบวงจร ม.97-103",
                "key_points": [],
                "practical_notes": [],
                "topics": ["สัญญาและการบริหารสัญญา"],
                "cites_sections": ["มาตรา 97"],
                "cites_clauses": [],
                "cites_circulars": [],
                "amends": [],
                "amended_by": [],
                "amendment_details": [],
                "supersedes": [],
                "superseded_by": [],
                "related": [],
                "source_url": "",
                "stale_warnings": [],
            },
        },
    }
    (sys_dir / "neuro_graph.json").write_text(
        json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return tmp_path


def test_normalizers():
    assert normalize_text("มาตรา ๕๖  ") == "มาตรา 56"
    assert normalize_compact("กค (กวจ) 0405.3/ว ๒๗๑") == "กคกวจ04053ว271"
    assert normalize_section_query("ม.๕๖") == "มาตรา 56"
    assert normalize_section_query("97") == "มาตรา 97"
    assert normalize_clause_query("ข้อ ๕๖") == "ข้อ 56"
    assert normalize_clause_query("161") == "ข้อ 161"


def test_brain_store_search_and_doc(sample_brain: Path):
    store = BrainStore(sample_brain)

    # Search by Thai circular number (with Thai numerals) + hierarchy grouping
    res = store.search_docs("ว ๒๗๑", group_by_hierarchy=True)
    assert res["returned"] >= 1
    assert res["results"][0]["id"] == "CIR-2568-69a11f1d"
    assert res["results"][0]["hierarchy_tier"] == 4
    assert "4_circular" in res["by_hierarchy"]
    assert "warnings" in res["results"][0]

    # Get document by short circular number with pagination
    doc = store.get_document("ว 271", offset=0, max_chars=500)
    assert doc["found"] is True
    assert doc["id"] == "CIR-2568-69a11f1d"
    assert doc["content_pagination"]["has_more"] is True
    assert doc["content_pagination"]["next_offset"] == 500

    # Check legal status (amended + cancelled)
    st_amended = store.check_legal_status("ว 271")
    assert st_amended["found"] is True
    assert st_amended["reports"][0]["status"] == "amended"
    assert st_amended["reports"][0]["amended_by"][0]["id"] == "CIR-2569-57821ff4"

    st_cancelled = store.check_legal_status("CIR-2568-old00001")
    assert st_cancelled["reports"][0]["status"] == "cancelled"
    assert "ห้ามนำไปอ้างอิง" in st_cancelled["reports"][0]["verdict"]

    # Section & clause search
    sec = store.search_by_section("56", include_inactive=True)
    assert sec["found"] is True
    assert sec["active_count"] == 1
    assert sec["inactive_count"] == 1

    cl = store.search_by_clause("ข้อ 43")
    assert cl["found"] is True
    assert cl["active_count"] == 2

    # Topic search
    topics_all = store.search_by_topic()
    assert topics_all["total_topics"] == 2
    topic_res = store.search_by_topic("สัญญา")
    assert topic_res["found"] is True
    assert topic_res["active_docs"][0]["id"] == "GUIDE-CONTRACT-2569"

    # Related synapses
    rel = store.get_related_docs("CIR-2568-69a11f1d")
    assert rel["found"] is True
    assert rel["amended_by"][0]["id"] == "CIR-2569-57821ff4"
    assert rel["related"][0]["id"] == "GUIDE-CONTRACT-2569"

    # Guides & brain status
    guides = store.list_guides()
    assert guides["total_guides"] == 1
    status = store.get_brain_status()
    assert status["total_nodes"] == 4
    assert "2026-12-25" in status["recent_changelog"]


def test_query_ranked_get_related_docs(tmp_path: Path):
    """get_related_docs ranks related neighbors by query, prunes inactive by default, and gives stop hints."""
    sys_dir = tmp_path / "99_System"
    sys_dir.mkdir(parents=True)
    doc_dir = tmp_path / "01_เอกสาร"
    doc_dir.mkdir(parents=True)

    (doc_dir / "base.md").write_text("# ระเบียบหลัก\n\nเนื้อหาทั่วไป", encoding="utf-8")
    (doc_dir / "r_penalty.md").write_text("# แนวทางงดหรือลดค่าปรับ\n\nการงดหรือลดค่าปรับตามมาตรา 102", encoding="utf-8")
    (doc_dir / "r_ebid.md").write_text("# แนวทาง e-bidding\n\nการประกวดราคาอิเล็กทรอนิกส์", encoding="utf-8")
    (doc_dir / "r_cancelled.md").write_text("# หนังสือเวียนค่าปรับเดิม (ยกเลิก)\n\nยกเลิกแล้ว", encoding="utf-8")

    graph = {
        "version": 2,
        "built_at": "2026-12-29T00:00:00+00:00",
        "meta": {},
        "hubs": {"sections": {}, "topics": {}, "years": {}},
        "chains": {"amendments": [], "supersessions": []},
        "health": {},
        "nodes": {
            "REG-BASE": {
                "id": "REG-BASE",
                "title": "ระเบียบหลัก",
                "vault_path": "01_เอกสาร/base.md",
                "doc_type": "ระเบียบ",
                "category": "ระเบียบ",
                "status": "active",
                "year_be": 2560,
                "amends": [],
                "amended_by": [],
                "supersedes": [],
                "superseded_by": [],
                "related": ["CIR-EBID", "CIR-CANCELLED", "CIR-PENALTY"],
            },
            "CIR-PENALTY": {
                "id": "CIR-PENALTY",
                "title": "แนวทางปฏิบัติการงดหรือลดค่าปรับ",
                "vault_path": "01_เอกสาร/r_penalty.md",
                "doc_type": "หนังสือเวียน",
                "category": "เวียน_กวจ",
                "status": "active",
                "year_be": 2568,
                "summary_1line": "หลักเกณฑ์งดหรือลดค่าปรับตามมาตรา 102",
                "related": [],
            },
            "CIR-EBID": {
                "id": "CIR-EBID",
                "title": "แนวทางปฏิบัติ e-bidding",
                "vault_path": "01_เอกสาร/r_ebid.md",
                "doc_type": "หนังสือเวียน",
                "category": "เวียน_กวจ",
                "status": "active",
                "year_be": 2569,
                "summary_1line": "แนวทางการประกวดราคาอิเล็กทรอนิกส์",
                "related": [],
            },
            "CIR-CANCELLED": {
                "id": "CIR-CANCELLED",
                "title": "แนวทางงดหรือลดค่าปรับเดิม (ยกเลิก)",
                "vault_path": "01_เอกสาร/r_cancelled.md",
                "doc_type": "หนังสือเวียน",
                "category": "เวียน_กวจ",
                "status": "cancelled",
                "year_be": 2564,
                "summary_1line": "แนวทางงดหรือลดค่าปรับเดิมที่ยกเลิกแล้ว",
                "related": [],
            },
        },
    }
    (sys_dir / "neuro_graph.json").write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    store = BrainStore(tmp_path)

    # Query-ranked: CIR-PENALTY should rank #1, CIR-CANCELLED should be pruned by default
    res = store.get_related_docs("REG-BASE", query="งดหรือลดค่าปรับ", limit=5)
    assert res["found"] is True
    assert res["related_total"] == 3
    assert res["related_hidden_inactive"] == 1
    assert res["related_matched_count"] == 1
    assert res["related"][0]["id"] == "CIR-PENALTY"
    assert res["related"][0]["score"] > 0
    assert all(r["id"] != "CIR-CANCELLED" for r in res["related"])
    assert any(
        rec["id"] == "CIR-PENALTY" and rec["priority"] == "query_matched_related"
        for rec in res["recommended_next"]
    )

    # With include_inactive=True, cancelled node is returned
    res_inc = store.get_related_docs("REG-BASE", query="งดหรือลดค่าปรับ", include_inactive=True, limit=5)
    assert res_inc["related_hidden_inactive"] == 0
    assert any(r["id"] == "CIR-CANCELLED" for r in res_inc["related"])

    # Unmatched query triggers clear stop_hint
    res_nomatch = store.get_related_docs("REG-BASE", query="การขึ้นทะเบียนที่ปรึกษาต่างประเทศ", limit=5)
    assert res_nomatch["related_matched_count"] == 0
    assert "หยุด" in res_nomatch["stop_hint"]


def test_resolve_legal_chain_and_cycle_guard(tmp_path: Path):
    """resolve_legal_chain walks superseded_by + amended_by deterministically with cycle & depth guards."""
    sys_dir = tmp_path / "99_System"
    sys_dir.mkdir(parents=True)

    graph = {
        "version": 2,
        "built_at": "2026-12-29T00:00:00+00:00",
        "meta": {},
        "hubs": {"sections": {}, "topics": {}, "years": {}},
        "chains": {"amendments": [], "supersessions": []},
        "health": {},
        "nodes": {
            # Supersession chain: OLD-1 -> OLD-2 -> CURR-3 (amended by CURR-3-AMD)
            "CIR-OLD-1": {
                "id": "CIR-OLD-1",
                "title": "หนังสือเวียนฉบับที่ 1",
                "doc_type": "หนังสือเวียน",
                "status": "superseded",
                "year_be": 2565,
                "superseded_by": ["CIR-OLD-2"],
                "amended_by": [],
            },
            "CIR-OLD-2": {
                "id": "CIR-OLD-2",
                "title": "หนังสือเวียนฉบับที่ 2",
                "doc_type": "หนังสือเวียน",
                "status": "superseded",
                "year_be": 2567,
                "superseded_by": ["CIR-CURR-3"],
                "amended_by": [],
            },
            "CIR-CURR-3": {
                "id": "CIR-CURR-3",
                "title": "หนังสือเวียนฉบับที่ 3 (หลัก)",
                "doc_type": "หนังสือเวียน",
                "status": "amended",
                "year_be": 2568,
                "superseded_by": [],
                "amended_by": ["CIR-CURR-3-AMD"],
            },
            "CIR-CURR-3-AMD": {
                "id": "CIR-CURR-3-AMD",
                "title": "หนังสือเวียนแก้ไขเพิ่มเติมฉบับที่ 3",
                "doc_type": "หนังสือเวียน",
                "status": "active",
                "year_be": 2569,
                "effective_date": "2569-05-01",
                "amendment_details": ["แก้ไขข้อ 4 เพิ่มข้อยกเว้น"],
                "superseded_by": [],
                "amended_by": [],
            },
            # Cancelled dead-end
            "CIR-DEAD": {
                "id": "CIR-DEAD",
                "title": "มาตรการที่ยกเลิกแล้ว",
                "doc_type": "หนังสือเวียน",
                "status": "cancelled",
                "year_be": 2566,
                "superseded_by": [],
                "amended_by": [],
            },
            # Intentional cycle: CYC-A <-> CYC-B
            "CYC-A": {
                "id": "CYC-A",
                "title": "โหนดวนลูป A",
                "doc_type": "หนังสือเวียน",
                "status": "amended",
                "year_be": 2568,
                "superseded_by": [],
                "amended_by": ["CYC-B"],
            },
            "CYC-B": {
                "id": "CYC-B",
                "title": "โหนดวนลูป B",
                "doc_type": "หนังสือเวียน",
                "status": "amended",
                "year_be": 2569,
                "superseded_by": [],
                "amended_by": ["CYC-A"],
            },
        },
    }
    (sys_dir / "neuro_graph.json").write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    store = BrainStore(tmp_path)

    # 1. Full multi-hop supersession + amendment chain in 1 call
    chain = store.resolve_legal_chain("CIR-OLD-1")
    assert chain["found"] is True
    assert chain["is_source_still_effective"] is False
    assert [d["id"] for d in chain["supersession_path"]] == [
        "CIR-OLD-1",
        "CIR-OLD-2",
        "CIR-CURR-3",
    ]
    assert [d["id"] for d in chain["effective_current_docs"]] == [
        "CIR-CURR-3",
        "CIR-CURR-3-AMD",
    ]
    assert chain["amendments"][0]["id"] == "CIR-CURR-3-AMD"
    assert chain["amendments"][0]["amendment_details"] == ["แก้ไขข้อ 4 เพิ่มข้อยกเว้น"]
    assert chain["stats"]["cycle_detected"] is False
    assert chain["stats"]["truncated"] is False

    # 2. Cancelled dead-end -> empty effective_current_docs
    dead = store.resolve_legal_chain("CIR-DEAD")
    assert dead["found"] is True
    assert dead["is_source_still_effective"] is False
    assert dead["effective_current_docs"] == []
    assert "ห้ามนำไปอ้างอิง" in dead["verdict"]

    # 3. Cycle protection terminates cleanly
    cyc = store.resolve_legal_chain("CYC-A", max_depth=5)
    assert cyc["found"] is True
    assert cyc["stats"]["cycle_detected"] is True
    assert cyc["stats"]["nodes_visited"] == 2
    assert "วนซ้ำ" in cyc["stop_reason"]

    # 4. max_depth truncation
    trunc = store.resolve_legal_chain("CIR-OLD-1", max_depth=1)
    assert trunc["stats"]["truncated"] is True
    assert trunc["stats"]["max_depth_reached"] == 1


def test_stdio_transport_end_to_end(sample_brain: Path):
    """Spawn the actual MCP server over stdio and exchange JSON-RPC messages."""
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "mcp_server",
            "--transport",
            "stdio",
            "--brain-dir",
            str(sample_brain),
        ],
        cwd=str(REPO_ROOT),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stdin and proc.stdout
    try:
        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1.0"},
            },
        }
        proc.stdin.write(json.dumps(init_req) + "\n")
        proc.stdin.flush()
        init_resp = json.loads(proc.stdout.readline())
        assert init_resp["id"] == 1
        assert "result" in init_resp

        # Send initialized notification
        proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
        )
        # List tools
        proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            + "\n"
        )
        proc.stdin.flush()
        tools_resp = json.loads(proc.stdout.readline())
        tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
        assert {
            "search_legal_docs",
            "get_document",
            "check_legal_status",
            "search_by_section",
            "search_by_clause",
            "search_by_topic",
            "get_related_docs",
            "resolve_legal_chain",
            "list_guides",
            "get_brain_status",
        }.issubset(tool_names)

        # Call a tool
        proc.stdin.write(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "check_legal_status", "arguments": {"identifier_or_query": "ว 271"}},
                }
            )
            + "\n"
        )
        proc.stdin.flush()
        call_resp = json.loads(proc.stdout.readline())
        text_payload = call_resp["result"]["content"][0]["text"]
        parsed = json.loads(text_payload)
        assert parsed["found"] is True
        assert parsed["reports"][0]["id"] == "CIR-2568-69a11f1d"
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_streamable_http_transport_and_auth(sample_brain: Path):
    """Test Streamable HTTP `/mcp` + `/health` and Bearer token middleware via ASGI TestClient."""
    from starlette.testclient import TestClient

    mcp, store = create_mcp_server(brain_dir=sample_brain)
    app = build_http_app(mcp, store, host="127.0.0.1", stateless=True, auth_token="secret-token")

    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        # /health is open
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert h.json()["total_nodes"] == 4

        # /mcp without token -> 401
        unauth = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert unauth.status_code == 401

        # /mcp with valid Bearer token -> initialize + tools/call succeed
        headers = {
            "Authorization": "Bearer secret-token",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        init_res = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest-http", "version": "1.0"},
                },
            },
            headers=headers,
        )
        assert init_res.status_code == 200
        assert "gprocurement-legal-brain" in init_res.text

        call_res = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "list_guides", "arguments": {}},
            },
            headers=headers,
        )
        assert call_res.status_code == 200
        assert "GUIDE-CONTRACT-2569" in call_res.text


@pytest.mark.skipif(not HAS_LIVE_BRAIN, reason="Live gprocurement-brain sibling repo not present")
def test_live_gprocurement_brain_queries():
    """Smoke-test real queries against the live 490-node gprocurement-brain vault."""
    store = BrainStore(LIVE_BRAIN_DIR)
    status = store.get_brain_status()
    assert status["total_nodes"] >= 400

    guides = store.list_guides()
    assert guides["total_guides"] >= 5

    res = store.search_docs("ตรวจรับพัสดุ")
    assert res["returned"] >= 1

    st = store.check_legal_status("ว 271")
    assert st["found"] is True
    assert st["reports"][0]["status"] == "amended"

    # Regression: single-bidder e-bidding & clause 56 must stay tightly filtered (never 400+ noise)
    res_ebid = store.search_docs("e-bidding ผู้ยื่นข้อเสนอรายเดียว", group_by_hierarchy=True, limit=10)
    assert res_ebid["total_matches"] <= 30
    titles_ebid = [r["title"] for r in res_ebid["results"]]
    assert any("ข้อ 56" in t for t in titles_ebid)  # ว 350
    assert any("ระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้าง" in t for t in titles_ebid)
    assert not any("เงินเพิ่ม" in t for t in titles_ebid)
    assert not any("คุ้มครองข้อมูลส่วนบุคคล" in t for t in titles_ebid)
    assert "2_regulation" in res_ebid["by_hierarchy"]

    res_cl56 = store.search_docs("ข้อ 56 ผู้ยื่นข้อเสนอรายเดียว", limit=10)
    assert res_cl56["total_matches"] <= 30
    assert "ข้อ 56" in res_cl56["results"][0]["title"]  # ว 350 ranked #1
    assert any("ผู้ยื่นข้อเสนอรายเดียว" in r["title"] for r in res_cl56["results"])  # ว 453

    cl = store.search_by_clause("ข้อ 56")
    assert cl["found"] is True
    assert any("ว350" in r["doc_no"].replace(" ", "") for r in cl["active_docs"])
