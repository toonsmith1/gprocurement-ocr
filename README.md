<p align="center">
  <img src="docs/images/logo.png" alt="KRIANGKRAI Neuro-Link Legal Brain" width="128" />
</p>

<h1 align="center">🧠 gprocurement-ocr & Neuro-Link Legal Brain</h1>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" /></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white" alt="Python 3.10+" /></a>
  <a href="mcp_server/README.md"><img src="https://img.shields.io/badge/MCP-Model%20Context%20Protocol-8A2BE2.svg" alt="MCP Server" /></a>
  <a href="https://toonsmith1.github.io/gprocurement-brain/"><img src="https://img.shields.io/badge/Live%20Demo-3D%20WebGL%20Observatory-00C853.svg" alt="Live 3D Observatory" /></a>
</p>

**ระบบคลังความรู้กฎหมายจัดซื้อจัดจ้างภาครัฐอัจฉริยะ (Thai Public Procurement Knowledge Graph, AI OCR Pipeline & MCP Server)**

โปรเจ็ค LegalTech / GovTech แบบครบวงจรสำหรับจัดเก็บ แปลงเอกสารราชการด้วย AI OCR เชื่อมโยงโครงข่ายกฎหมาย (**Neuro-Link Legal Brain**) ติดตามวงจรชีวิตกฎหมายที่ถูกแก้ไขหรือยกเลิกโดยอัตโนมัติ และเปิดช่องทางมาตรฐาน **Model Context Protocol (MCP)** ให้ AI Agent สืบค้นตัวบทกฎหมายได้อย่างแม่นยำ

> 🔬 **ทดลองใช้งานออนไลน์ทันที (ไม่ต้องติดตั้ง):** [3D WebGL Neuro-Link Observatory](https://toonsmith1.github.io/gprocurement-brain/)  
> 📘 **คู่มือการใช้งานสำหรับผู้ใช้ทั่วไป (ออนไลน์ / Obsidian / เชื่อมต่อ MCP):** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)  
> 🗂️ **คลังความรู้ Obsidian Vault:** [toonsmith1/gprocurement-brain](https://github.com/toonsmith1/gprocurement-brain)

---

## 🎬 ตัวอย่างการใช้งานจริงผ่าน ChatGPT + MCP (`คลังกฎหมายพัสดุ`)

เมื่อเชื่อมต่อ MCP Server เข้ากับ **ChatGPT** (หรือ Antigravity / Claude / Gemini) ผู้ใช้งานสามารถสอบถามปัญหาจัดซื้อจัดจ้างเป็นภาษาไทย ระบบจะสืบค้นหนังสือเวียน กวจ. ตัวบทกฎหมาย และ **ตรวจสอบสถานะการมีผลบังคับใช้ให้อัตโนมัติ** ก่อนตอบคำถาม:

<p align="center">
  <img src="docs/images/chatgpt-mcp-demo.png" alt="ตัวอย่างการสอบถามกฎหมายจัดซื้อจัดจ้างผ่าน ChatGPT เชื่อมต่อ MCP Server คลังกฎหมายพัสดุ" width="800" />
</p>

---

## 📚 คู่มือการใช้งานและการเชื่อมต่อ (User Guides)

| คู่มือ | เหมาะสำหรับ |
|---|---|
| **[📘 คู่มือการใช้งานสำหรับผู้ใช้งานทั่วไป & MCP](docs/USER_GUIDE.md)** | เจ้าหน้าที่พัสดุ, นักกฎหมาย และผู้ใช้ทั่วไปที่ต้องการใช้งานออนไลน์ผ่านเว็บ 3D, เปิดใน Obsidian, หรือเชื่อมต่อ AI ส่วนตัวผ่าน MCP Server (Windows / macOS / Linux) |
| **[🔌 เอกสารอ้างอิงทางเทคนิค MCP Server](mcp_server/README.md)** | นักพัฒนาที่ต้องการดูรายละเอียด MCP Tools, Resources, Prompts และตั้งค่า Remote Streamable HTTP + Bearer Auth |

---

## ✨ จุดเด่นและสถาปัตยกรรมหลัก (Key Capabilities)

### 1. 📄 Automated Legal Crawler & Typhoon AI OCR Pipeline (`run.py`)
- **Zero Poppler / Zero Playwright:** ใช้ `pypdfium2` แปลงไฟล์ PDF จาก `www.gprocurement.go.th` เป็นภาพทีละหน้า แล้วส่งแปลงเป็น Markdown ด้วย **Typhoon OCR API** (รันได้แม้บน Shared Hosting ที่ไม่มีสิทธิ์ `root`/`sudo`)
- **Resumable & Checkpoint-Safe:** จัดการสถานะด้วย WCM `<UUID>` แบบ atomic write (`state/processed.json`) พร้อมระบบแบ่งประมวลผลเอกสารขนาดใหญ่ 100–300 หน้า (`OCR_CHUNK_SIZE`) และ checkpoint ทีละหน้า
- **Accurate Cancellation Detection:** ตรวจจับเอกสารที่ถูกยกเลิกทั้งจากข้อความ `(ยกเลิก)`, `(ยกเลิกโดย...)` และ HTML strikethrough (`<s>`, `<del>`) พร้อมบันทึกหลักฐานใน `CANCELLED_INDEX.md`

### 2. 🧠 Neuro-Link Legal Brain & Lifecycle Radar (`build_brain.py`)
- **Deterministic + AI-Verified Knowledge Graph:** เชื่อมโยงโครงข่ายกฎหมายจัดซื้อจัดจ้างภาครัฐของไทยกว่า **530+ ฉบับ** (พ.ร.บ. พ.ศ. 2560, กฎกระทรวง, ระเบียบกระทรวงการคลัง, ประกาศราคากลาง, หนังสือเวียน กวจ./กรมบัญชีกลาง, คำวินิจฉัยอุทธรณ์, ข้อหารือ กวจ. และกฎหมายที่เกี่ยวข้อง) กว่า **8,500+ ไซแนปส์ (Synapses)**
- **Legal Lifecycle & Cascade Stale Warnings:** แยกสถานะกฎหมายอัตโนมัติ (`active` / `amended` / `superseded` / `cancelled`) บันทึกประวัติการเปลี่ยนแปลงใน `LEGAL_CHANGELOG.md` และแจ้งเตือนผลกระทบลูกโซ่เมื่อกฎหมายแม่บทมีการแก้ไขเพิ่มเติม
- **3D WebGL Observatory & Obsidian Vault:** สร้างหน้าเว็บสำรวจกราฟ 3 มิติแบบอินเทอร์แอกทีฟ (`index.html`) และคลัง Obsidian พร้อม Topic Hubs, Section Hubs และ Daily Digest

### 3. 🔌 Dual-mode MCP Server for AI Agents (`mcp_server/`)
- **Model Context Protocol (`gprocurement-legal-brain`):** เปิดให้ AI Agent (เช่น Antigravity, Claude, หรือ MCP clients อื่นๆ) เรียกใช้งานเครื่องมือสืบค้นกฎหมายแบบ Deterministic 100% (Zero LLM cost)
- **Hallucination Guardrails:** คืนค่าพร้อมคำเตือนสถานะกฎหมายและสายการแก้ไขเพิ่มเติม (`search_legal_docs`, `get_document`, `check_legal_status`, `search_by_section`, `search_by_topic`, `get_related_docs`, `resolve_legal_chain`, `list_guides`) ป้องกันไม่ให้ AI อ้างอิงหนังสือเวียนที่ถูกยกเลิกไปแล้ว
- **Dual Transport & Auto-Reload:** รองรับทั้ง **Local Stdio** และ **Remote Streamable HTTP** (`/mcp`, `/health`, Bearer Token Auth) พร้อมโหลดกราฟใหม่อัตโนมัติเมื่อข้อมูลอัปเดต

---

## 🏗️ สถาปัตยกรรมระบบ (System Architecture)

```mermaid
flowchart LR
    A["gprocurement.go.th<br/>(PDF กฎหมาย & หนังสือเวียน)"] -->|Crawler + pypdfium2| B["Typhoon OCR API<br/>(Markdown Extraction)"]
    B -->|Two-Folder Separation| C["Google Drive<br/>gprocurement-ocr/ (Read-Only Source)"]
    C -->|Deterministic Rules + AI Verification| D["Neuro-Link Brain Engine<br/>(build_brain.py)"]
    D --> E["3D WebGL Observatory<br/>(GitHub Pages)"]
    D --> F["Obsidian Vault<br/>(gprocurement-brain)"]
    D --> G["MCP Server<br/>(Stdio / Streamable HTTP)"]
    G --> H["AI Agents<br/>(Legal Q&A / Compliance Audit)"]
```

---

## 📁 โครงสร้างโปรเจ็ค (Project Structure)

```text
gprocurement-ocr/
├── run.py                      # สคริปต์ Crawler & Typhoon OCR Pipeline
├── build_brain.py              # เครื่องมือสร้าง Neuro-Link Legal Brain (Vault + Graph + 3D WebGL)
├── urls.txt                    # รายการ URL หมวดกฎหมายหลัก
├── urls_consultations.txt      # รายการ URL ข้อหารือ กวจ.
├── requirements.txt            # Python dependencies (pure wheels)
├── .env.example                # ตัวอย่างไฟล์ตั้งค่าสภาพแวดล้อม
├── LICENSE                     # สัญญาอนุญาต MIT
├── src/
│   ├── crawler.py              # ดึงหน้า HTML, ไล่ pagination และดาวน์โหลด PDF
│   ├── cancelled.py            # ตรวจจับเอกสารที่ถูกยกเลิกและ strikethrough
│   ├── ocr.py                  # แปลง PDF -> PNG (pypdfium2) -> Typhoon OCR -> Markdown
│   ├── state.py                # จัดการ state/processed.json และ CANCELLED_INDEX.md
│   └── brain/
│       ├── models.py           # โครงสร้างข้อมูล Neuron, Controlled Topics, BrainConfig
│       ├── extractor.py        # สกัดมาตรา ข้อ หนังสือเวียน และเมทาดาทากฎหมาย
│       ├── graph.py            # สร้างไซแนปส์สองทาง, Legal Lifecycle และ Cascade Warnings
│       ├── ai_linker.py        # จัดการแคชการวิเคราะห์และตรวจสอบความถูกต้องของความสัมพันธ์
│       ├── vault_writer.py     # สร้าง Obsidian Vault, MOCs, Legal Changelog และ Daily Digest
│       └── web_scanner.py      # สร้าง 3D WebGL Observatory (index.html)
├── mcp_server/                 # Dual-mode Model Context Protocol (MCP) Server
│   ├── server.py               # MCP Tools, Resources และ Prompts (Stdio & Streamable HTTP)
│   ├── brain_store.py          # ตัวค้นหาและไล่สายกราฟแบบ Deterministic + Auto-reload
│   └── README.md               # คู่มือการติดตั้งและเชื่อมต่อ MCP Server
├── scripts/                    # สคริปต์อัตโนมัติ (Drive Sync, GitHub Mirror, Batch Enrichment, Cron)
├── docs/                       # คู่มือการใช้งานสำหรับผู้ใช้ทั่วไปและ MCP (USER_GUIDE.md)
├── guides/                     # บทวิเคราะห์และคู่มือหลักด้านกฎหมายจัดซื้อจัดจ้างภาครัฐ
├── state/                      # สถานะระบบ, แคชการวิเคราะห์, Legal Overrides และ Changelog
└── tests/                      # ชุดทดสอบอัตโนมัติ (pytest)
```

---

## 🚀 การติดตั้งและเริ่มต้นใช้งาน (Quick Start)

### 1. ติดตั้งสภาพแวดล้อม (Installation)
```bash
git clone https://github.com/toonsmith1/gprocurement-ocr.git
cd gprocurement-ocr
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

สร้างไฟล์ `.env` จากไฟล์ตัวอย่างและกำหนด `TYPHOON_API_KEY`:
```bash
cp .env.example .env
```

### 2. รันระบบดึงข้อมูลและ OCR (`run.py`)
```bash
# ทดสอบดึงรายการและ Pagination (ไม่โหลด PDF / ไม่เรียก OCR)
python run.py --dry-run

# ทดสอบรันจริงแบบจำกัดจำนวน 2 ไฟล์
python run.py --limit 2

# รันเต็มรูปแบบตาม urls.txt
python run.py
```

### 3. สร้าง Neuro-Link Legal Brain (`build_brain.py`)
```bash
# สร้าง Obsidian Vault + neuro_graph.json + 3D WebGL Observatory โดยไม่เสียค่า API
python build_brain.py --no-ai
```

### 4. เชื่อมต่อ MCP Server (`mcp_server/`)
```bash
pip install -r mcp_server/requirements.txt

# โหมด Local Stdio (สำหรับ Antigravity / Claude Desktop / IDE)
python3 -m mcp_server --transport stdio

# โหมด Remote Streamable HTTP (สำหรับ Production / Server)
MCP_AUTH_TOKEN="your-secret-token" \
python3 -m mcp_server --transport streamable-http --host 0.0.0.0 --port 8000
```
ดูรายละเอียดการตั้งค่า `mcp_config.json` และรายการเครื่องมือทั้งหมดได้ที่ [mcp_server/README.md](mcp_server/README.md)

### 5. รันชุดทดสอบ (Testing)
```bash
python3 -m pytest -v
```

---

## ⚙️ ตัวเลือก CLI และการตั้งค่า `.env`

### ตัวเลือกคำสั่ง `run.py`
| Flag | คำอธิบาย |
|---|---|
| `--dry-run` | ดึงรายการและไล่ทุกหน้าเพื่อแสดงผลเท่านั้น ไม่โหลด PDF และไม่แก้ `state/processed.json` |
| `--limit N` | จำกัดจำนวน PDF ใหม่ที่จะดาวน์โหลดและ OCR ในรอบนั้นไม่เกิน `N` ไฟล์ |
| `--urls PATH` | ระบุไฟล์ URL อื่นแทน `urls.txt` |
| `--env PATH` | ระบุไฟล์ `.env` อื่น |
| `--rebuild-cancelled-index` | สร้าง `output/CANCELLED_INDEX.md` ใหม่จาก `state/processed.json` |
| `-v`, `--verbose` | แสดง debug log แบบละเอียด |

### ตัวแปรสำคัญใน `.env`
- `TYPHOON_API_KEY`: API Key จาก OpenTyphoon (`https://opentyphoon.ai`)
- `KEEP_PDF`: `false` (ลบ PDF ชั่วคราวหลังแปลง `.md` เสร็จ) หรือ `true`
- `REQUEST_DELAY_MIN` / `REQUEST_DELAY_MAX`: หน่วงเวลาสุ่มระหว่าง request ไปยังเว็บต้นทาง (ค่าเริ่มต้น `2.0`–`5.0` วินาที)
- `OCR_PAGE_DELAY`: หน่วงเวลาระหว่างหน้าเมื่อส่ง Typhoon OCR API (ค่าเริ่มต้น `3.2` วินาที)
- `OCR_CHUNK_SIZE` / `OCR_CHUNK_COOLDOWN`: แบ่งทำเอกสารขนาดใหญ่ทีละ `50` หน้า พร้อมคืน RAM และพักหน่วง `15` วินาที
- `OCR_CHECKPOINT_RESUME`: `true` บันทึกผลทีละหน้าลง `state/checkpoints/<uuid>/` เพื่อทำต่อได้ทันทีหากสะดุดกลางทาง
- `PDF_RENDER_DPI` / `PDF_MAX_IMAGE_DIM`: ความละเอียดและขนาดภาพสูงสุดสำหรับ `pypdfium2` (ค่าเริ่มต้น `200` DPI / `1800` px)

---

## ⚠️ ข้อจำกัดความรับผิดชอบทางกฎหมาย (Legal Disclaimer)

โปรเจ็คนี้จัดทำขึ้นเพื่อเป็นเครื่องมือช่วยสืบค้น จัดการความรู้ และสนับสนุนการปฏิบัติงานด้านการจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐเท่านั้น เนื้อหาที่ได้จากการแปลง OCR และการสรุปด้วย AI อาจมีความคลาดเคลื่อนได้ **ผู้ใช้งานควรตรวจสอบความถูกต้องกับต้นฉบับประกาศในราชกิจจานุเบกษา หรือเอกสารทางการของกรมบัญชีกลาง (`www.gprocurement.go.th`) เสมอ** ก่อนนำไปใช้อ้างอิงในการวินิจฉัยหรือดำเนินการทางกฎหมายที่มีผลผูกพัน

---

## 📄 สัญญาอนุญาต (License)

ซอร์สโค้ดและเครื่องมือทั้งหมดในโปรเจ็คนี้เผยแพร่ภายใต้สัญญาอนุญาต **[MIT License](LICENSE)**  
Copyright © 2026 Kriangkrai Chawsan (`toonsmith1`)

*หมายเหตุ: เอกสารกฎหมาย ระเบียบ ประกาศ และหนังสือเวียนของทางราชการเป็นข้อมูลสาธารณะตามกฎหมายไทย (พ.ร.บ.ลิขสิทธิ์ พ.ศ. 2537 มาตรา 7)*
