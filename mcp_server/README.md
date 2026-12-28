# Neuro-Link Legal Brain MCP Server (`gprocurement-legal-brain`)

Dual-mode **Model Context Protocol (MCP)** server สำหรับให้ **Antigravity** (และ MCP clients อื่นๆ) ดึงข้อมูลจากคลังความรู้กฎหมายจัดซื้อจัดจ้างภาครัฐ (`gprocurement-brain` — `99_System/neuro_graph.json` + เอกสาร Markdown + คู่มือหลัก) ไปใช้ถาม-ตอบ วิเคราะห์ข้อหารือ และตรวจสอบสถานะกฎหมายได้โดยตรง

- **Zero LLM cost**: ค้นหาและไล่สายความเชื่อมโยงแบบ Deterministic 100% บนเครื่อง/เซิร์ฟเวอร์ แล้วส่งข้อมูลพร้อมคำเตือนสถานะกฎหมาย (`active` / `amended` / `superseded` / `cancelled`) ให้ Antigravity เป็นผู้วิเคราะห์
- **Auto-reload**: ตรวจจับการอัปเดต `99_System/neuro_graph.json` อัตโนมัติ เมื่อ `git pull` หรือรัน `build_brain.py` ใหม่ ไม่ต้องรีสตาร์ตเซิร์ฟเวอร์
- **Dual-mode**: รองรับทั้ง **Local Stdio** (ใช้ในเครื่องผ่าน `mcp_config.json`) และ **Remote Streamable HTTP** (`/mcp` + `/health` พร้อม optional Bearer auth)

---

## เครื่องมือ (MCP Tools) ที่เปิดให้ Antigravity ใช้งาน

| Tool | หน้าที่ |
|---|---|
| `search_legal_docs` | ค้นหากฎหมาย ระเบียบ กฎกระทรวง หนังสือเวียน คำวินิจฉัยอุทธรณ์ และคู่มือ (รองรับเลขไทย/อารบิก, กรองสถานะ/หมวด/ปี, ค้นเนื้อหาเต็ม `include_fulltext=True`) |
| `get_document` | อ่านเนื้อหาฉบับเต็มของเอกสาร พร้อมเมทาดาทา คำเตือนสถานะกฎหมาย และแบ่งหน้า (`offset`, `max_chars`) สำหรับเอกสารยาว |
| `check_legal_status` | ตรวจสอบว่ากฎหมาย/หนังสือเวียนยังมีผลบังคับใช้ ถูกแก้ไขเพิ่มเติม หรือถูกยกเลิก/แทนที่โดยฉบับใด |
| `search_by_section` | ค้นหาเอกสารทั้งหมดที่อ้างอิงมาตราเฉพาะของ พ.ร.บ. จัดซื้อจัดจ้างฯ (เช่น `มาตรา 56`, `มาตรา 97`) แยก active/inactive |
| `search_by_topic` | ดูรายชื่อหัวข้อกฎหมายทั้งหมด หรือดึงเอกสารในหัวข้อที่ต้องการ |
| `get_related_docs` | ไล่สายความเชื่อมโยง (Synapses: `amends`, `amended_by`, `supersedes`, `superseded_by`, `related`) |
| `list_guides` | แสดงรายการคู่มือและบทวิเคราะห์หลักทั้งหมด (`02_บทวิเคราะห์และคู่มือ`) |
| `get_brain_status` | ดูภาพรวมคลังสมอง วันเวลาอัปเดตล่าสุด และ `LEGAL_CHANGELOG.md` ล่าสุด |

นอกจากนี้ยังมี Resources (`brain://overview`, `brain://guides`) และ Prompt (`thai_procurement_qa`)

---

## การติดตั้ง Dependencies

```bash
pip install -r mcp_server/requirements.txt
```

---

## วิธีใช้งานโหมดที่ 1: Local Stdio (แนะนำสำหรับ Antigravity App / IDE / CLI บนเครื่อง)

1. โคลนทั้ง 2 repo ไว้ข้างกัน (หรือกำหนด `BRAIN_DIR` ชี้ไปที่โฟลเดอร์ `gprocurement-brain` หรือ `vault/`):
   ```bash
   git clone https://github.com/toonsmith1/gprocurement-ocr.git
   git clone https://github.com/toonsmith1/gprocurement-brain.git
   ```
2. เปิดไฟล์ `~/.gemini/config/mcp_config.json` (ใน Antigravity App ไปที่ **Plugins > Installed > MCP Servers > Copy Config File Path**) แล้วเพิ่ม:

```json
{
  "mcpServers": {
    "gprocurement-legal-brain": {
      "command": "python3",
      "args": ["-m", "mcp_server", "--transport", "stdio"],
      "env": {
        "PYTHONPATH": "/ABSOLUTE/PATH/TO/gprocurement-ocr",
        "BRAIN_DIR": "/ABSOLUTE/PATH/TO/gprocurement-brain"
      }
    }
  }
}
```

> **หมายเหตุ:** หากใช้ virtualenv ให้เปลี่ยน `"command"` เป็น `/ABSOLUTE/PATH/TO/.venv/bin/python`

---

## วิธีใช้งานโหมดที่ 2: Remote Streamable HTTP (`/mcp`)

เหมาะสำหรับรันบนเซิร์ฟเวอร์ (เช่น Cloud Run, VPS, หรือ Seedhost) เพื่อให้ Antigravity เชื่อมต่อผ่าน URL `https://.../mcp` ได้จากทุกที่

### สตาร์ตเซิร์ฟเวอร์

```bash
# รันแบบ Local HTTP สำหรับทดสอบ
python3 -m mcp_server --transport streamable-http --host 127.0.0.1 --port 8000

# รันแบบ Production (รับทุก interface + ตั้ง Bearer token ป้องกัน)
MCP_AUTH_TOKEN="your-strong-secret-token" \
BRAIN_DIR="/path/to/gprocurement-brain" \
python3 -m mcp_server --transport streamable-http --host 0.0.0.0 --port 8000
```

Endpoints ที่เปิดใช้งาน:
- `POST /mcp` — Streamable HTTP MCP endpoint (Stateless by default; เพิ่ม `--stateful` หากต้องการ stateful sessions)
- `GET /health` — Health check endpoint (คืนค่า JSON สถานะคลังสมองและจำนวนโหนด)

ตัวแปรสภาพแวดล้อมเสริม:
- `BRAIN_DIR` — พาธไปยังโฟลเดอร์ `gprocurement-brain` (ถ้าไม่ตั้ง จะหา `../gprocurement-brain` หรือ `./vault` อัตโนมัติ)
- `MCP_AUTH_TOKEN` — หากตั้งค่า จะบังคับตรวจสอบ Header `Authorization: Bearer <token>` บน `/mcp`
- `MCP_ALLOWED_HOSTS` — รายชื่อ Host ที่อนุญาต (คั่นด้วย `,`) สำหรับกรณีอยู่หลัง Reverse Proxy

### ตั้งค่าใน Antigravity (`~/.gemini/config/mcp_config.json`)

```json
{
  "mcpServers": {
    "gprocurement-legal-brain": {
      "url": "https://your-mcp-domain.example.com/mcp"
    }
  }
}
```

---

## การรันชุดทดสอบ

```bash
python3 -m pytest -v tests/test_mcp_server.py
```
