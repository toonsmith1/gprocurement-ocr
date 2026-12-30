# 🧠 คู่มือการติดตั้งและใช้งาน Neuro-Link Legal Brain & MCP Server

คู่มือฉบับสมบูรณ์สำหรับการติดตั้ง ใช้งาน และเชื่อมต่อ **Neuro-Link Legal Brain** (คลังสมองกฎหมายจัดซื้อจัดจ้างภาครัฐ 3D WebGL + Obsidian Vault) และ **MCP Server (`gprocurement-legal-brain`)** สำหรับเชื่อมต่อ AI Agent

> 📄 หากต้องการคู่มือติดตั้งระบบ **Crawler & Typhoon AI OCR** บน Seedhost.eu / Linux ดูได้ที่ [USER_MANUAL.md](USER_MANUAL.md) หรือฉบับ [PDF](USER_MANUAL.pdf)

---

## สารบัญ
1. [วิธีใช้งานสำหรับผู้ใช้ทั่วไป (ไม่ต้องติดตั้งโปรแกรม / ไม่ต้องเขียนโค้ด)](#1-วิธีใช้งานสำหรับผู้ใช้ทั่วไป-ไม่ต้องติดตั้งโปรแกรม--ไม่ต้องเขียนโค้ด)
2. [การติดตั้งและเปิดใช้งานเป็น Obsidian Vault บนคอมพิวเตอร์](#2-การติดตั้งและเปิดใช้งานเป็น-obsidian-vault-บนคอมพิวเตอร์)
3. [การติดตั้งระบบสร้างสมอง (Build Engine) สำหรับนักพัฒนา](#3-การติดตั้งระบบสร้างสมอง-build-engine-สำหรับนักพัฒนา)
4. [การติดตั้งและเชื่อมต่อ MCP Server กับ AI Agent](#4-การติดตั้งและเชื่อมต่อ-mcp-server-กับ-ai-agent)
5. [การซิงค์ข้อมูลและรันอัตโนมัติ (Google Drive / GitHub / Cron)](#5-การซิงค์ข้อมูลและรันอัตโนมัติ-google-drive--github--cron)
6. [การแก้ปัญหาที่พบบ่อย (Troubleshooting)](#6-การแก้ปัญหาที่พบบ่อย-troubleshooting)

---

## 1. วิธีใช้งานสำหรับผู้ใช้ทั่วไป (ไม่ต้องติดตั้งโปรแกรม / ไม่ต้องเขียนโค้ด)

เปิดใช้งาน **3D WebGL Neuro-Link Observatory** ผ่านเว็บเบราว์เซอร์ได้ทันที (รองรับทั้งคอมพิวเตอร์และมือถือ):

🔗 **https://toonsmith1.github.io/gprocurement-brain/**

### ความสามารถบนหน้าเว็บ X-Ray Scanner
- **ค้นหากฎหมายทันที (Instant Search):** พิมพ์ชื่อเรื่อง เลขที่หนังสือเวียน (เช่น `ว 420`, `ว 738`), มาตรา (`มาตรา 56`, `มาตรา 103`) หรือคำสำคัญ
- **ตรวจสอบสถานะกฎหมายด้วยสี (Color-Coded Legal Lifecycle):**
  - 🟢 **Active:** กฎหมาย/หนังสือเวียนที่ยังมีผลบังคับใช้
  - 🟡 **Amended:** กฎหมายที่มีฉบับแก้ไขเพิ่มเติมภายหลัง (กดดูสายการแก้ไขได้)
  - 🔴 **Superseded / Cancelled:** กฎหมายหรือหนังสือเวียนที่ถูกยกเลิก/แทนที่แล้ว (แสดงลิงก์ไปยังฉบับใหม่ที่นำมาใช้แทน)
- **สำรวจโครงข่าย 3 มิติ (Interactive 3D Graph):** คลิกที่โหนดใดก็ได้เพื่อดูสรุปสาระสำคัญ ประเด็นที่ควรระวังสำหรับเจ้าหน้าที่พัสดุ และเส้นเชื่อมโยง (Synapses) ไปยังมาตราและคำวินิจฉัยที่เกี่ยวข้อง

---

## 2. การติดตั้งและเปิดใช้งานเป็น Obsidian Vault บนคอมพิวเตอร์

เหมาะสำหรับเจ้าหน้าที่พัสดุ นักกฎหมาย หรือผู้ที่ต้องการจดโน้ตเพิ่มเติมและสืบค้นแบบออฟไลน์

### ขั้นตอนที่ 1: ติดตั้งแอป Obsidian
ดาวน์โหลดฟรีได้ที่ [https://obsidian.md](https://obsidian.md) (รองรับ Windows, macOS, Linux)

### ขั้นตอนที่ 2: ดาวน์โหลดคลังความรู้ `gprocurement-brain`
เลือกได้ 2 วิธี:
- **วิธีที่ A (แนะนำ — อัปเดตง่ายด้วย Git):**
  ```bash
  git clone https://github.com/toonsmith1/gprocurement-brain.git
  ```
  *(เมื่อต้องการรับข้อมูลอัปเดตล่าสุดในวันถัดไป เพียงรัน `git pull` ในโฟลเดอร์นี้)*
- **วิธีที่ B (ไม่ต้องใช้ Git):**
  ไปที่ [github.com/toonsmith1/gprocurement-brain](https://github.com/toonsmith1/gprocurement-brain) → กดปุ่มสีเขียว **Code** → **Download ZIP** แล้วแตกไฟล์

### ขั้นตอนที่ 3: เปิดใช้งานใน Obsidian
1. เปิดโปรแกรม **Obsidian** → เลือก **Open folder as vault** → เลือกโฟลเดอร์ `gprocurement-brain`
2. เริ่มต้นที่ไฟล์ **`00_MOC/BRAIN_MAP.md`** (ศูนย์กลางแผนที่กฎหมาย)
3. ดูบันทึกการเปลี่ยนแปลงสถานะกฎหมายได้ที่ **`00_MOC/LEGAL_CHANGELOG.md`**
4. กด `Ctrl+G` (Windows) หรือ `Cmd+G` (macOS) เพื่อเปิด **Graph View**

---

## 3. การติดตั้งระบบสร้างสมอง (Build Engine) สำหรับนักพัฒนา

สำหรับผู้ที่ต้องการรัน `build_brain.py` เพื่อสร้าง Vault, กราฟความรู้ และ 3D WebGL HTML เอง

### ความต้องการของระบบ (Prerequisites)
- **Python 3.10+**
- **Git**

### ขั้นตอนการติดตั้ง
```bash
# 1. โคลนโปรเจ็ค
git clone https://github.com/toonsmith1/gprocurement-ocr.git
cd gprocurement-ocr

# 2. สร้าง Virtual Environment และติดตั้งแพ็กเกจ
python3 -m venv .venv
source .venv/bin/activate        # บน Windows PowerShell: .venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

# 3. ตั้งค่าไฟล์ .env (กรณีต้องการรัน OCR หรือ AI Enrich)
cp .env.example .env
```

### คำสั่งสร้าง Neuro-Link Brain (`build_brain.py`)
```bash
# สร้าง Vault + neuro_graph.json + index.html แบบ 100% ฟรี (ใช้กฎ Deterministic + Cache ที่มีอยู่)
python build_brain.py --no-ai

# ระบุโฟลเดอร์ต้นทาง (.md) และโฟลเดอร์ปลายทาง (vault) เอง
python build_brain.py --no-ai --output-dir drive_cache --vault-dir vault

# สร้างพร้อม Daily Digest ประจำวัน
python build_brain.py --no-ai --digest-ids "CIR-2569-8809490c" --digest-date "2026-12-30"
```

---

## 4. การติดตั้งและเชื่อมต่อ MCP Server กับ AI Agent

**MCP Server (`gprocurement-legal-brain`)** ช่วยให้ AI Agent (เช่น Antigravity, Claude Desktop, Cursor หรือ MCP Client อื่นๆ) สามารถสืบค้นกฎหมาย ไล่สายการแก้ไข และเช็กสถานะยกเลิกได้โดยตรงแบบ **Zero LLM Cost**

### ขั้นตอนที่ 1: ติดตั้ง Dependencies ของ MCP Server
```bash
cd gprocurement-ocr
pip install -r mcp_server/requirements.txt
```
*(แนะนำให้โคลนคลัง `gprocurement-brain` ไว้ข้างๆ กันเพื่อให้มีข้อมูลกราฟล่าสุด)*
```bash
git clone https://github.com/toonsmith1/gprocurement-brain.git ../gprocurement-brain
```

### ขั้นตอนที่ 2: เลือกโหมดการเชื่อมต่อ

#### โหมด A: Local Stdio (แนะนำสำหรับใช้งานบนเครื่องส่วนตัว)
เพิ่มการตั้งค่าลงในไฟล์ `mcp_config.json` ของ AI Client (เช่น `~/.gemini/config/mcp_config.json` สำหรับ Antigravity หรือ `claude_desktop_config.json` สำหรับ Claude Desktop):

```json
{
  "mcpServers": {
    "gprocurement-legal-brain": {
      "command": "/ABSOLUTE/PATH/TO/gprocurement-ocr/.venv/bin/python",
      "args": ["-m", "mcp_server", "--transport", "stdio"],
      "env": {
        "PYTHONPATH": "/ABSOLUTE/PATH/TO/gprocurement-ocr",
        "BRAIN_DIR": "/ABSOLUTE/PATH/TO/gprocurement-brain"
      }
    }
  }
}
```

#### โหมด B: Remote Streamable HTTP (สำหรับรันบนเซิร์ฟเวอร์ / Cloud Run / VPS)
1. สตาร์ตเซิร์ฟเวอร์พร้อมตั้งรหัสผ่าน Bearer Token:
   ```bash
   MCP_AUTH_TOKEN="your-strong-secret-token" \
   BRAIN_DIR="/path/to/gprocurement-brain" \
   python3 -m mcp_server --transport streamable-http --host 0.0.0.0 --port 8000
   ```
2. ตรวจสอบสถานะเซิร์ฟเวอร์ที่ `GET http://localhost:8000/health`
3. เชื่อมต่อจาก Client ด้วย URL: `https://your-domain.example.com/mcp`

### เครื่องมือที่ AI Agent เรียกใช้งานได้ (MCP Tools)
| Tool | ความสามารถ |
|---|---|
| `search_legal_docs` | ค้นหากฎหมาย หนังสือเวียน คำวินิจฉัยอุทธรณ์ ข้อหารือ (รองรับเลขไทย/อารบิก และค้นหาเนื้อหาเต็ม) |
| `get_document` | อ่านเนื้อหาฉบับเต็มพร้อมคำเตือนสถานะกฎหมายและระบบแบ่งหน้า |
| `check_legal_status` | ตรวจสอบว่ากฎหมายยังมีผลบังคับใช้ ถูกแก้ไข หรือถูกยกเลิกโดยฉบับใด |
| `search_by_section` | ค้นหาเอกสารทั้งหมดที่อ้างอิงมาตราเฉพาะของ พ.ร.บ. 2560 (เช่น `มาตรา 56`, `มาตรา 103`) |
| `search_by_topic` | ค้นหาเอกสารตามหมวดหัวข้อกฎหมายจัดซื้อจัดจ้าง |
| `get_related_docs` | ไล่สายความเชื่อมโยง (Synapses) แบบจัดอันดับความเกี่ยวข้อง |
| `resolve_legal_chain` | ไล่สายประวัติการแก้ไขเพิ่มเติมและยกเลิกแบบป้องกันวงรอบ (Cycle-safe) |
| `list_guides` / `get_brain_status` | ดึงคู่มือวิเคราะห์หลักและดูภาพรวมคลังสมองล่าสุด |

ดูรายละเอียดเชิงเทคนิคเพิ่มเติมได้ที่ [mcp_server/README.md](../mcp_server/README.md)

---

## 5. การซิงค์ข้อมูลและรันอัตโนมัติ (Google Drive / GitHub / Cron)

ระบบออกแบบให้แยกโฟลเดอร์ต้นทางและปลายทางอย่างเด็ดขาด (Strict 2-Folder Separation):
- **`gprocurement-ocr/` (Read-Only Source):** เก็บเฉพาะไฟล์ `.md` ดิบจาก OCR และ `_triage/`
- **`gprocurement-brain/` (Write-Only Vault):** เก็บเฉพาะ Obsidian Vault และ `index.html` ที่สร้างเสร็จแล้ว

```bash
# ดึงไฟล์ OCR ล่าสุดจาก Google Drive
python scripts/sync_drive_brain.py pull --source-folder gprocurement-ocr --output-dir drive_cache

# สร้าง Brain ใหม่
python build_brain.py --no-ai --output-dir drive_cache

# ซิงค์ Vault ขึ้น Google Drive และ GitHub Pages
python scripts/sync_drive_brain.py push --brain-folder gprocurement-brain --vault-dir vault
python scripts/sync_github_brain.py --vault-dir vault
```

---

## 6. การแก้ปัญหาที่พบบ่อย (Troubleshooting)

| อาการที่พบ | สาเหตุและวิธีแก้ไข |
|---|---|
| `ModuleNotFoundError: No module named 'yaml'` หรือ `'dotenv'` | ตรวจสอบว่าเปิดใช้งาน `.venv` แล้ว และรัน `pip install -r requirements.txt` |
| MCP Server หาไฟล์ `neuro_graph.json` ไม่เจอ | ตั้งค่า Environment Variable `BRAIN_DIR` ให้ชี้ไปยังโฟลเดอร์ที่มี `99_System/neuro_graph.json` |
| อัปเดตข้อมูลใหม่แล้วแต่ AI ยังเห็นข้อมูลเดิม | ให้รัน `git pull` ในโฟลเดอร์ `gprocurement-brain` (MCP Server มีระบบ **Auto-reload** จะโหลดกราฟใหม่อัตโนมัติโดยไม่ต้องรีสตาร์ต) |
| ต้องการรันทดสอบความถูกต้องของระบบทั้งหมด | รันคำสั่ง `python3 -m pytest -v` ในโฟลเดอร์ `gprocurement-ocr` |
