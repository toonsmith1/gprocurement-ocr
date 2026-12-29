"""Dual-mode MCP Server for the Thai Public Procurement Neuro-Link Legal Brain.

Supports:
  1. Local Stdio transport (`--transport stdio`, default) for Antigravity App / IDE / CLI.
  2. Remote Streamable HTTP transport (`--transport streamable-http`) exposing `/mcp`
     and `/health` (with optional `MCP_AUTH_TOKEN` Bearer authentication).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from .brain_store import BrainStore

# Support both mcp 2.x (MCPServer) and mcp 1.x (FastMCP)
try:
    from mcp.server.mcpserver import MCPServer as _BaseMCPServer

    _MCP_MAJOR = 2
except ImportError:
    from mcp.server.fastmcp import FastMCP as _BaseMCPServer  # type: ignore[no-redef]

    _MCP_MAJOR = 1

SERVER_INSTRUCTIONS = """
คุณกำลังเชื่อมต่อกับคลังความรู้กฎหมายจัดซื้อจัดจ้างภาครัฐของไทย (Neuro-Link Legal Brain — ฐานข้อมูลไฟล์ Markdown + neuro_graph.json ครอบคลุม พ.ร.บ. 2560, กฎกระทรวง, ระเบียบฯ 2560 และฉบับแก้ไข, หนังสือเวียน กวจ./กรมบัญชีกลาง, ข้อหารือ กวจ., คำวินิจฉัยอุทธรณ์ และคู่มือวิเคราะห์หลัก)

แนวทางการใช้เครื่องมือสำหรับตอบคำถามกฎหมายอย่างแม่นยำ (ยึดลำดับชั้นกฎหมาย + กฎการเดินกราฟแบบมีขอบเขต):
1. เริ่มจาก `search_legal_docs(..., group_by_hierarchy=True)` หรือ `list_guides` เพื่อวางโครงคำตอบตามลำดับชั้นกฎหมาย:
   - ลำดับ 1: พ.ร.บ. จัดซื้อจัดจ้างฯ พ.ศ. 2560
   - ลำดับ 2: กฎกระทรวง และ ระเบียบกระทรวงการคลังฯ พ.ศ. 2560 (พร้อมฉบับแก้ไข)
   - ลำดับ 3: คู่มือวิเคราะห์หลัก และ ประกาศ/หลักเกณฑ์ราคากลาง
   - ลำดับ 4: หนังสือเวียน กวจ. และ กรมบัญชีกลาง
   - ลำดับ 5: ข้อหารือ กวจ., คำวินิจฉัยอุทธรณ์ และกฎหมายที่เกี่ยวข้อง
2. ใช้ `search_by_section` สำหรับค้นตามมาตรา พ.ร.บ. (เช่น `มาตรา 56`) และ `search_by_clause` สำหรับค้นตามข้อระเบียบฯ พ.ศ. 2560 (เช่น `ข้อ 56`, `ข้อ 161`)
3. กฎการไล่สายสถานะกฎหมาย (Mandatory Lifecycle Traversal):
   - ก่อนอ้างอิงหนังสือเวียนหรือกฎกระทรวงใด ให้ตรวจสถานะด้วย `check_legal_status` เสมอ ห้ามอ้างเอกสารที่ `cancelled` หรือ `superseded` ว่าเป็นกฎหมายปัจจุบัน
   - หากพบเอกสารสถานะ `amended` หรือ `superseded` ให้เรียก `resolve_legal_chain(identifier)` **ครั้งเดียวจบ** เพื่อไล่สาย `superseded_by` และ `amended_by` จนถึงเอกสารที่มีผลบังคับใช้ปัจจุบัน (`effective_current_docs`) โดยไม่ต้องไล่ทีละก้าวเอง
4. กฎการขยายเอกสารเกี่ยวข้องและกฎการหยุด (Query-Guided Traversal & Stopping Rules):
   - เมื่อต้องการหาเอกสารเชื่อมโยงเพิ่มเติม ให้ส่ง `query` เข้า `get_related_docs(identifier, query="<คำถาม>", limit=8)` เสมอ และพิจารณาเฉพาะรายการใน `recommended_next` ที่ตรงคำถาม
   - **ห้ามวิ่งย้อนกลับ** สาย `amends`/`supersedes` หรือเข้าโหนด `cancelled` เว้นแต่ผู้ใช้ถามประวัติการแก้ไขเปรียบเทียบ
   - **เพดานการเดินกราฟ:** ขยายสายเชื่อมโยงไม่เกิน **2 ก้าว (Max 2 hops)** และเปิดอ่านฉบับเต็มด้วย `get_document` ไม่เกิน **5–6 ฉบับ** ต่อคำถาม
   - **จุดหยุด (Stop Immediately):** หยุดเดินกราฟทันทีเมื่อได้ข้อมูลครบ 3 ชั้น (หลักกฎหมายแม่บท + ฉบับแก้ไขล่าสุด + หนังสือเวียน/ข้อยกเว้นที่ `active`) หรือเมื่อ `stop_hint` / `stop_reason` แจ้งว่าถึงปลายสายแล้ว
5. เมื่อตอบผู้ใช้ ให้ระบุเลขหนังสือ (`doc_no`), ชื่อเรื่อง, ปี พ.ศ., สถานะกฎหมาย และลิงก์อ้างอิง (`source_url`) ให้ชัดเจนเสมอ
""".strip()


def _to_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def create_mcp_server(brain_dir: str | Path | None = None) -> tuple[_BaseMCPServer, BrainStore]:
    """Create and configure the MCP server instance bound to a BrainStore."""
    store = BrainStore(brain_dir=brain_dir)

    if _MCP_MAJOR >= 2:
        mcp = _BaseMCPServer(
            name="gprocurement-legal-brain",
            title="Thai Public Procurement Legal Brain (Neuro-Link)",
            instructions=SERVER_INSTRUCTIONS,
            log_level="WARNING",
        )
    else:
        mcp = _BaseMCPServer(
            name="gprocurement-legal-brain",
            instructions=SERVER_INSTRUCTIONS,
        )

    @mcp.tool()
    def search_legal_docs(
        query: str,
        status: str | None = None,
        category: str | None = None,
        doc_type: str | None = None,
        year_be: int | None = None,
        include_fulltext: bool = False,
        group_by_hierarchy: bool = False,
        limit: int = 10,
    ) -> str:
        """ค้นหากฎหมาย ระเบียบ กฎกระทรวง หนังสือเวียน คำวินิจฉัยอุทธรณ์ และคู่มือในคลังจัดซื้อจัดจ้างภาครัฐ

        รองรับการแยกคำอ้างอิงกฎหมาย (มาตรา/ข้อ/ว), การถ่วงน้ำหนักคำสำคัญ (IDF), คำพ้องกฎหมายไทย,
        การค้นเนื้อหาไฟล์ Markdown อัตโนมัติเมื่อเมทาดาทาไม่พอ และการจัดลำดับชั้นกฎหมาย (hierarchy_tier 1–5)

        Args:
            query: คำค้นหา เช่น "ว 271", "e-bidding ผู้ยื่นข้อเสนอรายเดียว", "ข้อ 56 รายเดียว", "งดหรือลดค่าปรับ"
            status: กรองตามสถานะ: "active", "amended", "superseded", "cancelled" (เว้นว่างเพื่อค้นทั้งหมด)
            category: กรองตามหมวด เช่น "เวียน_กวจ", "เวียน_กรมบัญชีกลาง", "การอุทธรณ์_จัดซื้อ", "02_บทวิเคราะห์และคู่มือ"
            doc_type: กรองตามประเภท เช่น "หนังสือเวียน", "กฎกระทรวง", "ระเบียบ", "พ.ร.บ.", "คำวินิจฉัยอุทธรณ์", "บทวิเคราะห์และคู่มือ"
            year_be: กรองตามปี พ.ศ. เช่น 2568, 2569
            include_fulltext: หาก True จะบังคับค้นในเนื้อหาฉบับเต็มของไฟล์ Markdown ทุกฉบับ (ปกติระบบจะ fallback ค้นเนื้อหาให้อัตโนมัติเมื่อเมทาดาทาพบไม่พอ)
            group_by_hierarchy: หาก True จะเพิ่มผลลัพธ์จัดกลุ่มตามลำดับชั้นกฎหมาย (`by_hierarchy`: พ.ร.บ. → ระเบียบ/กฎกระทรวง → คู่มือ → หนังสือเวียน → ข้อหารือ/อุทธรณ์)
            limit: จำนวนผลลัพธ์สูงสุด (ค่าเริ่มต้น 10, สูงสุด 30)
        """
        return _to_json(
            store.search_docs(
                query,
                status=status,
                category=category,
                doc_type=doc_type,
                year_be=year_be,
                include_fulltext=include_fulltext,
                group_by_hierarchy=group_by_hierarchy,
                limit=limit,
            )
        )

    @mcp.tool()
    def get_document(
        identifier: str,
        offset: int = 0,
        max_chars: int = 12000,
    ) -> str:
        """ดึงข้อมูลเมทาดาทา คำเตือนสถานะกฎหมาย และเนื้อหาฉบับเต็มของเอกสาร

        Args:
            identifier: รหัสโหนด (เช่น "CIR-2568-69a11f1d", "GUIDE-CONTRACT-INSPECTION-2569"), เลขหนังสือ (เช่น "ว 271"), UUID 6 ตัวแรก หรือบางส่วนของชื่อเรื่อง
            offset: ตำแหน่งอักขระเริ่มต้นสำหรับอ่านเอกสารยาวต่อจากรอบก่อน (ค่าเริ่มต้น 0)
            max_chars: จำนวนอักขระสูงสุดที่ดึงต่อครั้ง (ค่าเริ่มต้น 12000, สูงสุด 40000)
        """
        return _to_json(store.get_document(identifier, offset=offset, max_chars=max_chars))

    @mcp.tool()
    def check_legal_status(identifier_or_query: str) -> str:
        """ตรวจสอบสถานะการบังคับใช้ของกฎหมาย/หนังสือเวียน ว่ายังใช้ได้ ถูกแก้ไขเพิ่มเติม หรือถูกยกเลิก/แทนที่โดยฉบับใด

        Args:
            identifier_or_query: รหัสโหนด, เลขหนังสือ (เช่น "ว 271", "ว 680") หรือชื่อกฎหมาย
        """
        return _to_json(store.check_legal_status(identifier_or_query))

    @mcp.tool()
    def search_by_section(
        section: str,
        include_inactive: bool = False,
        limit: int = 25,
    ) -> str:
        """ค้นหาเอกสารทั้งหมดที่อ้างอิงมาตราเฉพาะของ พ.ร.บ. จัดซื้อจัดจ้างฯ พ.ศ. 2560 (เรียงตามลำดับชั้นกฎหมาย)

        Args:
            section: เลขมาตรา เช่น "มาตรา 56", "56", "มาตรา 97", "ม.102"
            include_inactive: หาก True จะรวมเอกสารที่ถูกยกเลิก/แทนที่แล้วด้วย
            limit: จำนวนเอกสารสูงสุดที่คืนค่า (ค่าเริ่มต้น 25)
        """
        return _to_json(
            store.search_by_section(section, include_inactive=include_inactive, limit=limit)
        )

    @mcp.tool()
    def search_by_clause(
        clause: str,
        include_inactive: bool = False,
        limit: int = 25,
    ) -> str:
        """ค้นหาเอกสารทั้งหมดที่อ้างอิงข้อเฉพาะของระเบียบกระทรวงการคลังฯ พ.ศ. 2560 (เรียงตามลำดับชั้นกฎหมาย)

        Args:
            clause: เลขข้อระเบียบ เช่น "ข้อ 56", "56", "ข้อ 75", "ข้อ 161"
            include_inactive: หาก True จะรวมเอกสารที่ถูกยกเลิก/แทนที่แล้วด้วย
            limit: จำนวนเอกสารสูงสุดที่คืนค่า (ค่าเริ่มต้น 25)
        """
        return _to_json(
            store.search_by_clause(clause, include_inactive=include_inactive, limit=limit)
        )

    @mcp.tool()
    def search_by_topic(
        topic: str | None = None,
        include_inactive: bool = False,
        limit: int = 20,
    ) -> str:
        """ดูรายชื่อหัวข้อกฎหมายทั้งหมด (เมื่อไม่ระบุ topic) หรือดึงเอกสารทั้งหมดในหัวข้อนั้น

        Args:
            topic: ชื่อหัวข้อหรือบางส่วนของชื่อหัวข้อ (เว้นว่างเพื่อดูรายชื่อหัวข้อทั้งหมดในคลัง)
            include_inactive: หาก True จะรวมเอกสารที่ถูกยกเลิก/แทนที่แล้วด้วย
            limit: จำนวนเอกสารสูงสุดที่คืนค่า (ค่าเริ่มต้น 20)
        """
        return _to_json(
            store.search_by_topic(topic, include_inactive=include_inactive, limit=limit)
        )

    @mcp.tool()
    def get_related_docs(
        identifier: str,
        query: str | None = None,
        include_inactive: bool = False,
        limit: int = 8,
    ) -> str:
        """ไล่สายความเชื่อมโยง (Synapses) ของเอกสารแบบคัดกรองตามคำถาม พร้อมคำแนะนำสายที่ควรถัดไป (recommended_next) และจุดหยุด (stop_hint)

        Args:
            identifier: รหัสโหนด, เลขหนังสือ (เช่น "ว 271") หรือชื่อเรื่อง
            query: คำถามหรือคำสำคัญเพื่อจัดอันดับเอกสารในกลุ่ม related ให้ตรงประเด็นที่สุด (แนะนำให้ส่งเสมอเมื่อขยายกราฟ)
            include_inactive: หาก True จะรวมเอกสารสถานะ cancelled/superseded ในกลุ่ม related ด้วย (ค่าเริ่มต้น False)
            limit: จำนวนเอกสารในกลุ่ม related สูงสุดที่คืนค่า (ค่าเริ่มต้น 8, สูงสุด 30)
        """
        return _to_json(
            store.get_related_docs(
                identifier,
                query=query,
                include_inactive=include_inactive,
                limit=limit,
            )
        )

    @mcp.tool()
    def resolve_legal_chain(
        identifier: str,
        max_depth: int = 5,
    ) -> str:
        """ไล่สายสถานะกฎหมายแบบอัตโนมัติในครั้งเดียว (superseded_by และ amended_by) พร้อมระบบกันลูป เพื่อหาชุดเอกสารที่มีผลบังคับใช้ปัจจุบัน (effective_current_docs)

        ใช้เครื่องมือนี้ทันทีเมื่อพบเอกสารสถานะ amended หรือ superseded เพื่อลดจำนวนรอบการเรียกเครื่องมือและป้องกันการเดินกราฟวนซ้ำ

        Args:
            identifier: รหัสโหนด, เลขหนังสือ (เช่น "ว 271", "ว 877") หรือชื่อเรื่อง
            max_depth: ความลึกสูงสุดในการไล่สาย (ค่าเริ่มต้น 5, สูงสุด 10)
        """
        return _to_json(store.resolve_legal_chain(identifier, max_depth=max_depth))

    @mcp.tool()
    def list_guides() -> str:
        """แสดงรายการคู่มือและบทวิเคราะห์หลักทั้งหมด (02_บทวิเคราะห์และคู่มือ) พร้อมสรุปย่อสำหรับตั้งต้นตอบคำถาม"""
        return _to_json(store.list_guides())

    @mcp.tool()
    def get_brain_status(changelog_lines: int = 15) -> str:
        """ดูภาพรวมคลังสมอง: วันเวลาอัปเดตล่าสุด จำนวนเอกสารแยกตามสถานะ/ประเภท และบันทึกการเปลี่ยนแปลงกฎหมายล่าสุด

        Args:
            changelog_lines: จำนวนรายการล่าสุดจาก LEGAL_CHANGELOG.md (ค่าเริ่มต้น 15)
        """
        return _to_json(store.get_brain_status(changelog_lines=changelog_lines))

    @mcp.resource("brain://overview")
    def resource_overview() -> str:
        """ภาพรวมคลังความรู้กฎหมายจัดซื้อจัดจ้างภาครัฐ (Neuro-Link Legal Brain)."""
        return _to_json(store.get_brain_status(changelog_lines=20))

    @mcp.resource("brain://guides")
    def resource_guides() -> str:
        """รายการคู่มือและบทวิเคราะห์หลักทั้งหมดในคลังสมอง."""
        return _to_json(store.list_guides())

    @mcp.prompt()
    def thai_procurement_qa(question: str) -> str:
        """สร้างแนวทางตอบข้อหารือกฎหมายจัดซื้อจัดจ้างภาครัฐอย่างเป็นระบบจากคลังสมอง"""
        return (
            f"กรุณาตอบคำถามกฎหมายจัดซื้อจัดจ้างภาครัฐต่อไปนี้โดยอ้างอิงจากเครื่องมือ MCP ของ "
            f"gprocurement-legal-brain:\n\n"
            f"คำถาม: {question}\n\n"
            f"ขั้นตอน:\n"
            f"1. ค้นหาคู่มือหลัก (`list_guides`) และเอกสารที่เกี่ยวข้อง (`search_legal_docs` / `search_by_section`)\n"
            f"2. ตรวจสอบสถานะกฎหมายทุกฉบับที่ใช้อ้างอิงด้วย `check_legal_status` เพื่อป้องกันการอ้างเอกสารที่ยกเลิกแล้ว\n"
            f"3. อ่านรายละเอียดข้อกฎหมายจาก `get_document`\n"
            f"4. สรุปคำตอบเป็นภาษาไทยที่ชัดเจน พร้อมระบุฐานกฎหมาย (มาตรา/ข้อ/เลขหนังสือ ว/ปี พ.ศ.), ข้อควรระวัง และแหล่งอ้างอิง"
        )

    return mcp, store


def build_http_app(
    mcp: _BaseMCPServer,
    store: BrainStore,
    *,
    host: str = "127.0.0.1",
    stateless: bool = True,
    auth_token: str | None = None,
    allowed_hosts: list[str] | None = None,
) -> Any:
    """Build the Starlette ASGI app for Streamable HTTP (`/mcp`) + `/health`."""
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    if _MCP_MAJOR >= 2:
        transport_security = None
        if allowed_hosts:
            from mcp.server.transport_security import TransportSecuritySettings

            transport_security = TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=allowed_hosts,
                validate_origin=False,
            )
        app = mcp.streamable_http_app(
            streamable_http_path="/mcp",
            stateless_http=stateless,
            host=host,
            transport_security=transport_security,
        )
    else:
        mcp.settings.stateless_http = stateless  # type: ignore[attr-defined]
        mcp.settings.streamable_http_path = "/mcp"  # type: ignore[attr-defined]
        app = mcp.streamable_http_app()

    async def health_endpoint(_request: Request) -> JSONResponse:
        status = store.get_brain_status(changelog_lines=1)
        return JSONResponse(
            {
                "status": "ok",
                "server": "gprocurement-legal-brain",
                "transport": "streamable-http",
                "built_at": status.get("built_at"),
                "total_nodes": status.get("total_nodes"),
                "by_status": status.get("by_status"),
            }
        )

    app.routes.insert(0, Route("/health", health_endpoint, methods=["GET"]))

    if auth_token:

        class BearerAuthMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request: Request, call_next: Any) -> Any:
                if request.url.path == "/health":
                    return await call_next(request)
                auth_header = request.headers.get("authorization", "")
                if auth_header != f"Bearer {auth_token}":
                    return JSONResponse(
                        {"error": "Unauthorized: invalid or missing Bearer token"},
                        status_code=401,
                    )
                return await call_next(request)

        app.add_middleware(BearerAuthMiddleware)

    return app


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Neuro-Link Legal Brain MCP Server (Dual-mode: Stdio + Streamable HTTP)"
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=os.environ.get("MCP_TRANSPORT", "stdio"),
        help="Transport mode: 'stdio' (default, local) or 'streamable-http' (remote HTTP /mcp)",
    )
    parser.add_argument(
        "--brain-dir",
        default=os.environ.get("BRAIN_DIR"),
        help="Path to gprocurement-brain vault directory containing 99_System/neuro_graph.json",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("MCP_HOST", "127.0.0.1"),
        help="Bind host for streamable-http mode (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", os.environ.get("MCP_PORT", "8000"))),
        help="Bind port for streamable-http mode (default: 8000 or $PORT)",
    )
    parser.add_argument(
        "--stateful",
        action="store_true",
        help="Use stateful HTTP sessions instead of stateless mode (streamable-http only)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    # Ensure all logging goes to stderr so stdout stays strictly reserved for JSON-RPC in stdio mode
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    args = parse_args(argv)
    mcp, store = create_mcp_server(brain_dir=args.brain_dir)

    if args.transport == "stdio":
        mcp.run(transport="stdio")
        return

    import uvicorn

    auth_token = os.environ.get("MCP_AUTH_TOKEN") or None
    raw_hosts = os.environ.get("MCP_ALLOWED_HOSTS", "")
    allowed_hosts = [h.strip() for h in raw_hosts.split(",") if h.strip()] or None
    app = build_http_app(
        mcp,
        store,
        host=args.host,
        stateless=not args.stateful,
        auth_token=auth_token,
        allowed_hosts=allowed_hosts,
    )
    sys.stderr.write(
        f"Starting Neuro-Link Legal Brain MCP (Streamable HTTP) on "
        f"http://{args.host}:{args.port}/mcp (brain={store.brain_dir})\n"
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
