# คู่มือการใช้งานระบบ gprocurement-ocr (ฉบับสมบูรณ์)

**ระบบอัตโนมัติสำหรับดึงไฟล์เอกสาร PDF กฎ/ระเบียบ จากเว็บไซต์กรมบัญชีกลาง (`www.gprocurement.go.th`) และแปลงเป็นไฟล์ Markdown (`.md`) ด้วย Typhoon OCR API**

- **เวอร์ชันเอกสาร:** 1.1 (ธันวาคม 2569 — เพิ่มขั้นตอน SSH + tmux แบบละเอียด)
- **สภาพแวดล้อมเป้าหมาย:** Seedhost.eu Shared Hosting (`Python 3.10+`, ไม่มีสิทธิ์ `root`/`sudo`, ไม่ต้องติดตั้ง `poppler-utils`)
- **Repository:** `https://github.com/toonsmith1/gprocurement-ocr`

---

## สารบัญ

1. [ภาพรวมระบบและสถาปัตยกรรม](#1-ภาพรวมระบบและสถาปัตยกรรม)
2. [โครงสร้างไฟล์และโฟลเดอร์ของโปรเจ็ค](#2-โครงสร้างไฟล์และโฟลเดอร์ของโปรเจ็ค)
3. [การติดตั้งตั้งแต่เริ่มต้นบน Seedhost.eu](#3-การติดตั้งตั้งแต่เริ่มต้นบน-seedhosteu)
4. [การตั้งค่าไฟล์ `urls.txt` (หมวดเอกสารและ URL)](#4-การตั้งค่าไฟล์-urlstxt-หมวดเอกสารและ-url)
5. [ตารางอ้างอิงการตั้งค่าในไฟล์ `.env`](#5-ตารางอ้างอิงการตั้งค่าในไฟล์-env)
6. [วิธีใช้งานคำสั่ง CLI และการรันงานเบื้องหลัง](#6-วิธีใช้งานคำสั่ง-cli-และการรันงานเบื้องหลัง)
7. [การจัดการเอกสารขนาดใหญ่ 100–300+ หน้า (Chunking & Auto-Resume)](#7-การจัดการเอกสารขนาดใหญ่-100300-หน้า-chunking--auto-resume)
8. [ระบบตรวจจับและข้ามเอกสารที่ยกเลิก](#8-ระบบตรวจจับและข้ามเอกสารที่ยกเลิก)
9. [โครงสร้างไฟล์ผลลัพธ์ `.md` และไฟล์สถานะ `processed.json`](#9-โครงสร้างไฟล์ผลลัพธ์-md-และไฟล์สถานะ-processedjson)
10. [การทดสอบ การบำรุงรักษา และการแก้ปัญหาที่พบบ่อย](#10-การทดสอบ-การบำรุงรักษา-และการแก้ปัญหาที่พบบ่อย)

---

## 1. ภาพรวมระบบและสถาปัตยกรรม

`gprocurement-ocr` ออกแบบมาให้รันจบในคำสั่งเดียว (`python run.py`) บนเครื่อง Shared Hosting ที่มีข้อจำกัดเรื่องสิทธิ์และทรัพยากร โดยเน้นความเสถียร ประหยัดพื้นที่ดิสก์/RAM และไม่เรียก API ซ้ำซ้อน

### ความสามารถหลัก
- **รองรับหลายหมวดเอกสารผ่าน `urls.txt`:** เพิ่มหรือลบ URL หมวดจาก `www.gprocurement.go.th` ได้ตามต้องการ รองรับตั้งชื่อโฟลเดอร์หมวดเป็นภาษาไทยหรือภาษาอังกฤษ
- **ไล่ Pagination ครบทุกหน้าอัตโนมัติ:** แกะลิงก์หน้าถัดไปของ IBM WebSphere Portal (`_nextPage`, `Link to next page`, `>`) ด้วย `urllib.parse.urljoin` พร้อมระบบป้องกัน pagination loop
- **ไม่ต้องใช้ `poppler` หรือ `Playwright`:** ใช้ `requests` + `BeautifulSoup` ดึง HTML ตรงๆ และใช้ `pypdfium2` (wheel สำเร็จรูป ~4 MB รองรับ Python 3.10+) แปลงหน้า PDF เป็นภาพ PNG เพื่อส่งให้ Typhoon OCR API
- **กันโหลดซ้ำและกัน OCR ซ้ำด้วย WCM UUID:** ใช้ `<UUID>` จากลิงก์ `/wps/wcm/connect/<UUID>/...` เป็นรหัสอ้างอิงหลัก บันทึกแบบ atomic write ลง `state/processed.json`
- **คัดกรองเอกสารที่ยกเลิกอัตโนมัติ:** ข้ามทั้งแบบระบุในชื่อเรื่อง เช่น `(ยกเลิก)` และแบบขีดฆ่า HTML (`<s>`, `<del>`, `line-through`) โดยไม่เผลอข้ามฉบับใหม่ที่ชื่อขึ้นต้นด้วย "ยกเลิก..." พร้อมบันทึกหลักฐานลง `output/CANCELLED_INDEX.md`
- **รองรับหนังสือหนา 100–300+ หน้า:** แบ่งประมวลผลเป็นชุดละ 50 หน้า คืน RAM ระหว่างชุด หน่วงพักระหว่างชุด และเซฟ checkpoint ทีละหน้าเพื่อให้กลับมาทำต่อได้ทันทีหากสะดุดกลางทาง
- **ป้องกันการรันซ้อน:** ใช้ไฟล์ล็อก `state/run.lock` (`fcntl.flock`) กันไม่ให้เผลอเปิดรัน 2 โปรเซสพร้อมกัน

### ขั้นตอนการทำงานของระบบ (Pipeline Flow)

```text
[1] อ่าน urls.txt & .env + ล็อก state/run.lock (กันรันซ้อน)
         │
         ▼
[2] Crawl หน้าเว็บ www.gprocurement.go.th + ไล่ Pagination ทุกหน้า (หน่วง 2–5 วิ/request)
         │
         ▼
[3] ดึงรายการ PDF + WCM <UUID> + วันที่ + ชื่อเรื่อง
         │
         ├── UUID อยู่ใน state/processed.json (done / skipped_cancelled) ──► ข้ามทันที
         │
         ├── ตรวจพบว่าเป็นเอกสารยกเลิก (แท็ก/ขีดฆ่า) ──► บันทึก skipped_cancelled
         │                                               + อัปเดต output/CANCELLED_INDEX.md
         ▼
[4] ดาวน์โหลด PDF ชั่วคราวลง tmp_pdfs/<category>/<uuid>.pdf (ตรวจ header %PDF)
         │
         ▼
[5] แบ่งทำทีละชุด (OCR_CHUNK_SIZE=50 หน้า) ด้วย pypdfium2 -> PNG (ด้านยาวสุด ≤ 1800px)
    ├── ส่งทีละภาพเข้า Typhoon OCR API (หน่วง OCR_PAGE_DELAY=3.2 วิ/หน้า + retry/backoff)
    ├── เซฟ checkpoint รายหน้าลง state/checkpoints/<uuid>/page_XXXX.md
    └── จบชุด 50 หน้า -> ปิด-เปิด PDFium คืน RAM + พัก OCR_CHUNK_COOLDOWN=15 วิ
         │
         ▼
[6] รวมเป็นไฟล์ .md (พร้อม YAML Frontmatter) ลง output/<category>/ แบบ atomic write
         │
         ▼
[7] อัปเดต state/processed.json (status: "done") -> ลบ checkpoint -> ลบ PDF ชั่วคราว (ถ้า KEEP_PDF=false)
```

---

## 2. โครงสร้างไฟล์และโฟลเดอร์ของโปรเจ็ค

```text
/home1/toonsmith/gprocurement-ocr/
├── run.py                  # สคริปต์หลักสำหรับรันผ่าน CLI (python run.py)
├── urls.txt                # รายการ URL หมวดเอกสารที่ต้องการดึง
├── requirements.txt        # รายการ Python packages (pure wheels ไม่พึ่ง poppler)
├── .env                    # ไฟล์ตั้งค่าจริงและ TYPHOON_API_KEY (ไม่ถูก push ขึ้น GitHub)
├── .env.example            # แม่แบบไฟล์ .env
├── .gitignore              # รายการไฟล์ที่ git ยกเว้น (.env, .venv, tmp_pdfs, logs, lock)
├── README.md               # สรุปการใช้งานฉบับย่อ
├── docs/
│   ├── USER_MANUAL.md      # คู่มือการใช้งานฉบับสมบูรณ์ (Markdown)
│   └── USER_MANUAL.pdf     # คู่มือการใช้งานฉบับสมบูรณ์ (PDF)
├── src/
│   ├── config.py           # โหลดค่าจาก .env และตรวจสอบความถูกต้องของ API Key
│   ├── urls_loader.py      # อ่าน urls.txt และตั้งชื่อโฟลเดอร์หมวด
│   ├── crawler.py          # ดึง HTML, แกะตาราง/ลิงก์ WCM, ไล่ Pagination, โหลด PDF
│   ├── cancelled.py        # ตรวจจับเอกสารที่ยกเลิก (ข้อความ + HTML strikethrough)
│   ├── ocr.py              # แปลง PDF->PNG (pypdfium2), เรียก Typhoon OCR, chunking & resume
│   └── state.py            # อ่าน/เขียน state/processed.json และสร้าง CANCELLED_INDEX.md
├── tests/
│   └── test_pipeline.py    # ชุดทดสอบ Unit Tests (11 เคส)
├── output/
│   ├── CANCELLED_INDEX.md  # ตารางสรุปรายการเอกสารยกเลิกทั้งหมดที่ถูกข้าม
│   └── <category>/         # โฟลเดอร์เก็บไฟล์ .md แยกตามหมวด
├── state/
│   ├── processed.json      # ฐานข้อมูลสถานะ UUID ทั้งหมด
│   ├── checkpoints/        # ที่พักผล OCR รายหน้าของไฟล์ที่กำลังทำอยู่ (ลบทิ้งเมื่อจบไฟล์)
│   └── run.lock            # ไฟล์ล็อกป้องกันการรันซ้อน
├── tmp_pdfs/               # ที่พักไฟล์ PDF ชั่วคราวระหว่างแปลง (ลบอัตโนมัติถ้า KEEP_PDF=false)
└── logs/
    └── run.log             # บันทึกประวัติการทำงานทั้งหมด
```

---

## 3. การติดตั้งตั้งแต่เริ่มต้นบน Seedhost.eu

### ขั้นตอนที่ 1: เชื่อมต่อ SSH เข้าเครื่อง Seedhost
เปิด Terminal (macOS/Linux) หรือ PowerShell (Windows) แล้วเชื่อมต่อ SSH ด้วยข้อมูลจากหน้า Client Area ของ Seedhost:

```bash
ssh toonsmith@<ชื่อเซิร์ฟเวอร์>.seedhost.eu
```

### ขั้นตอนที่ 2: ดาวน์โหลดโค้ดจาก GitHub
```bash
git clone https://github.com/toonsmith1/gprocurement-ocr.git /home1/toonsmith/gprocurement-ocr
cd /home1/toonsmith/gprocurement-ocr
```
*(Repo นี้รวมไฟล์ `.md` ที่แปลงเสร็จแล้ว 27 ไฟล์ของหมวด `ministerial_regulations` และ `state/processed.json` ไว้ให้แล้ว เพื่อไม่ให้ต้องรันซ้ำ)*

### ขั้นตอนที่ 3: สร้าง Python Virtual Environment (`venv`) และติดตั้งแพ็กเกจ
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### ขั้นตอนที่ 4: สร้างไฟล์ `.env` และใส่ `TYPHOON_API_KEY`

**1) คัดลอกไฟล์แม่แบบและตั้งสิทธิ์ให้อ่านได้เฉพาะเจ้าของบัญชี:**

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

**2) แก้บรรทัด `TYPHOON_API_KEY` ให้เป็นคีย์จริงจาก [https://opentyphoon.ai](https://opentyphoon.ai) (ไม่ต้องใส่เครื่องหมายคำพูด):**

```dotenv
TYPHOON_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
```

**3) บันทึกและออกจาก `nano`:** กด `Ctrl+O` -> กด `Enter` -> กด `Ctrl+X`  
*(หมายเหตุ: หากกด `Ctrl+V` วางในหน้าต่าง SSH ไม่ได้ ให้ใช้ **คลิกขวา** หรือกด `Ctrl+Shift+V` / `Shift+Insert` แทน)*

### ขั้นตอนที่ 5: ตรวจสอบความพร้อมก่อนใช้งานจริง
```bash
python run.py --dry-run
```
หากตั้งค่าถูกต้อง จะแสดงสรุปหมวด, จำนวนหน้า pagination, จำนวนไฟล์ที่ทำแล้ว (`Already handled`) และไฟล์ใหม่ (`New (would OCR)`) โดยไม่มี error

---

## 4. การตั้งค่าไฟล์ `urls.txt` (หมวดเอกสารและ URL)

เปิดแก้ไขไฟล์ `urls.txt` ด้วยคำสั่ง `nano urls.txt` โดยรองรับกฎดังนี้:

- ใส่ **1 URL ต่อ 1 บรรทัด**
- บรรทัดว่าง และบรรทัดที่ขึ้นต้นด้วย `#` จะถูกข้ามโดยอัตโนมัติ
- หากวาง URL ซ้ำ ระบบจะตัดรายการซ้ำให้อัตโนมัติ
- หากวาง URL ยาวที่มีพารามิเตอร์ WebSphere Portal (`!ut/p/...`) ระบบจะตัดส่วน state ออกเมื่อตั้งชื่อโฟลเดอร์

### รูปแบบการระบุหมวดหมู่ (เลือกใช้ได้ 2 แบบ)

1. **วาง URL ล้วนๆ** — ระบบจะใช้ส่วนท้ายของ URL path เป็นชื่อโฟลเดอร์โดยอัตโนมัติ
2. **กำหนดชื่อโฟลเดอร์เองด้วยเครื่องหมายขีดตั้ง `|`** (ไม่ใช่ `:`) — รองรับทั้ง **ภาษาอังกฤษและภาษาไทย**

```text
# ตัวอย่าง urls.txt (วาง URL ล้วนๆ -> ได้โฟลเดอร์ output/ministerial_regulations/)
https://www.gprocurement.go.th/wps/portal/egp/Regulation/ministerial_regulations/

# ตัวอย่างการตั้งชื่อโฟลเดอร์เองเป็นภาษาไทย (ใช้ | คั่น)
คู่มือราคากลาง | https://www.gprocurement.go.th/wps/portal/egp/Regulation/...
หนังสือเวียน | https://www.gprocurement.go.th/wps/portal/egp/Regulation/...

# ตัวอย่างการตั้งชื่อโฟลเดอร์เองเป็นภาษาอังกฤษ
circular_letters | https://www.gprocurement.go.th/wps/portal/egp/Regulation/...
```

> **ข้อควรทราบ:** ระบบตรวจการซ้ำด้วย `<UUID>` ใน `state/processed.json` ไม่ใช่ชื่อโฟลเดอร์ ดังนั้นหากภายหลังเปลี่ยนชื่อหมวดของ URL เดิม ระบบจะยังคงข้ามไฟล์ที่ทำเสร็จไปแล้วโดยไม่เสียโควตา OCR ซ้ำ

---

## 5. ตารางอ้างอิงการตั้งค่าในไฟล์ `.env`

| ตัวแปร | ค่าเริ่มต้น | คำอธิบายและคำแนะนำ |
|---|---:|---|
| `TYPHOON_API_KEY` | *(ต้องระบุ)* | API Key จาก OpenTyphoon (จำเป็นเฉพาะรันจริง ไม่ต้องใช้ตอน `--dry-run`) |
| `TYPHOON_OCR_MODEL` | `typhoon-ocr` | รุ่นโมเดล Typhoon OCR (`typhoon-ocr` คือรุ่น 1.5 ที่แนะนำ) |
| `TYPHOON_BASE_URL` | `https://api.opentyphoon.ai/v1` | Endpoint ของ Typhoon API (รองรับ OpenAI-compatible URL) |
| `KEEP_PDF` | `false` | `false` = ลบ PDF ชั่วคราวหลังแปลง `.md` เสร็จ, `true` = เก็บ PDF ต้นฉบับไว้ใน `tmp_pdfs/<category>/` |
| `REQUEST_DELAY_MIN` | `2.0` | เวลาหน่วงต่ำสุด (วินาที) ระหว่าง request ไปยัง `www.gprocurement.go.th` |
| `REQUEST_DELAY_MAX` | `5.0` | เวลาหน่วงสูงสุด (วินาที) ระหว่าง request (ระบบจะสุ่มค่าระหว่าง min–max) |
| `OCR_PAGE_DELAY` | `3.2` | เวลาหน่วง (วินาที) ระหว่างแต่ละหน้าเมื่อส่ง Typhoon OCR (API จำกัด 20 req/min ≈ 3.1 วิ/req) |
| `OCR_CHUNK_SIZE` | `50` | จำนวนหน้าสูงสุดต่อ 1 ชุดสำหรับไฟล์ใหญ่ (ปิด-เปิด PDFium ใหม่เพื่อคืน RAM ทุกจบชุด) |
| `OCR_CHUNK_COOLDOWN` | `15.0` | เวลาพักหน่วง (วินาที) ระหว่างชุดละ 50 หน้า |
| `OCR_CHECKPOINT_RESUME` | `true` | `true` = เซฟผล OCR รายหน้าลง `state/checkpoints/<uuid>/` เพื่อทำต่อจากหน้าเดิมหากสะดุด |
| `OCR_SPLIT_OUTPUT` | `false` | `false` = รวมทุกหน้าเป็น `.md` 1 ไฟล์, `true` = แยกไฟล์ย่อยละไม่เกิน `OCR_CHUNK_SIZE` หน้าพร้อมสารบัญ |
| `PDF_RENDER_DPI` | `200` | ความละเอียด (DPI) ตอนแปลง PDF เป็น PNG ด้วย `pypdfium2` |
| `PDF_MAX_IMAGE_DIM` | `1800` | ความยาวสูงสุดของด้านที่ยาวที่สุดของภาพ (พิกเซล) ตามคำแนะนำของ Typhoon OCR |
| `REQUEST_TIMEOUT` | `30` | Timeout (วินาที) ต่อ 1 HTTP request |
| `MAX_RETRIES` | `3` | จำนวนครั้งสูงสุดในการลองใหม่เมื่อเกิด timeout / HTTP 429 / 5xx |
| `OUTPUT_DIR` | `output` | โฟลเดอร์เก็บไฟล์ `.md` และ `CANCELLED_INDEX.md` |
| `STATE_FILE` | `state/processed.json` | ตำแหน่งไฟล์ฐานข้อมูลสถานะ UUID |
| `TMP_DIR` | `tmp_pdfs` | โฟลเดอร์พักไฟล์ PDF ชั่วคราว |
| `LOG_FILE` | `logs/run.log` | ตำแหน่งไฟล์บันทึกการทำงาน |

---

## 6. วิธีใช้งานคำสั่ง CLI และการรันงานเบื้องหลัง

### ตาราง CLI Flags ทั้งหมด

| คำสั่ง / Flag | หน้าที่การทำงาน |
|---|---|
| `python run.py` | รันเต็มรูปแบบทุกหมวดใน `urls.txt` (ข้ามไฟล์ที่ทำแล้วและไฟล์ยกเลิกอัตโนมัติ) |
| `python run.py --dry-run` | ตรวจรายการทุกหมวด + ไล่ทุกหน้า + แสดงไฟล์ที่ถูกคัดออกเป็นยกเลิก **โดยไม่โหลด PDF ไม่เรียก OCR และไม่แก้ state** |
| `python run.py --limit N` | จำกัดให้ดาวน์โหลดและ OCR ไฟล์ใหม่ไม่เกิน `N` ไฟล์ในรอบนั้น (เหมาะสำหรับทดสอบ 1–2 ไฟล์แรก) |
| `python run.py --dry-run --limit N` | จำลองการรันแบบจำกัด `N` ไฟล์เพื่อดูว่าจะประมวลผลไฟล์ไหนบ้าง |
| `python run.py --urls path/to/file.txt` | ใช้ไฟล์รายการ URL อื่นแทน `urls.txt` |
| `python run.py --env path/to/.env` | ใช้ไฟล์ `.env` อื่น |
| `python run.py --rebuild-cancelled-index` | สร้างไฟล์ `output/CANCELLED_INDEX.md` ใหม่จากข้อมูลใน `state/processed.json` แล้วจบการทำงาน |
| `python run.py -v` หรือ `--verbose` | เปิด debug log แบบละเอียด |

### ขั้นตอนมาตรฐานทุกครั้งเมื่อเพิ่มหมวดเอกสารใหม่
```bash
cd /home1/toonsmith/gprocurement-ocr
source .venv/bin/activate

# 1. เพิ่ม URL ใหม่ลง urls.txt
nano urls.txt

# 2. เช็กชื่อหมวด, จำนวนหน้า pagination, และรายการยกเลิกก่อน (ฟรี)
python run.py --dry-run

# 3. ทดสอบแปลงจริง 1 ไฟล์แรกก่อนเพื่อเช็กคุณภาพ .md
python run.py --limit 1

# 4. เมื่อเรียบร้อยแล้ว สั่งรันทั้งหมดแบบเบื้องหลัง (ปิดคอมได้เลย)
```

### วิธีรันเบื้องหลังบน Seedhost แล้วปิดเครื่องคอมได้ทันที (SSH + `tmux` / `nohup`)

> **หมายเหตุเรื่อง Bandwidth:** ทั้ง `tmux` และ `nohup` ใช้ bandwidth บน Seedhost **เท่ากัน 100%** และเมื่อตัดการเชื่อมต่อ SSH แล้วจะไม่ใช้เน็ตฝั่งคอมพิวเตอร์ของคุณเลย (`0 KB/s`)

#### วิธีที่ A: ใช้ SSH + `tmux` (แนะนำ — ปิดคอมได้ และกลับมาดูหน้าจอรันสดๆ ได้เหมือนเดิม)

**ขั้นที่ 1: เชื่อมต่อ SSH เข้าเครื่อง Seedhost**

```bash
ssh toonsmith@<ชื่อเซิร์ฟเวอร์>.seedhost.eu
```

**ขั้นที่ 2: เปิดห้อง `tmux` ชื่อ `ocr`**

```bash
tmux new -s ocr
```
*(หากเคยเปิดห้อง `ocr` ค้างไว้แล้ว ให้ใช้ `tmux attach -t ocr` แทน — เช็กรายชื่อห้องที่เปิดอยู่ได้ด้วย `tmux ls`)*

**ขั้นที่ 3: เข้าโฟลเดอร์โปรเจ็ค เปิด `.venv` และสั่งรันข้างในห้อง `tmux`**

```bash
cd /home1/toonsmith/gprocurement-ocr
source .venv/bin/activate
python run.py
```

**ขั้นที่ 4: ปล่อยรันเบื้องหลัง (Detach) แล้วปิดคอมได้เลย**

1. พอเห็นข้อความ `Processing:` / `OCR page ...` เริ่มวิ่งแล้ว ให้กดปุ่ม **`Ctrl+B`** แล้ว **ปล่อยมือ** จากนั้นกดปุ่ม **`D`**
2. หน้าจอจะกลับออกมาที่ SSH ปกติและแสดงข้อความ `[detached (from session ocr)]`
3. พิมพ์ `exit` เพื่อตัด SSH แล้ว **ปิดคอมพิวเตอร์ได้เลย** (สคริปต์จะรันต่อบน Seedhost จนจบเอง)

**ขั้นที่ 5: กลับมาดูความคืบหน้า หรือสั่งรันรอบใหม่หลังงานเก่าเสร็จ**

1. เปิด SSH เข้า Seedhost ใหม่ (`ssh toonsmith@<ชื่อเซิร์ฟเวอร์>.seedhost.eu`) แล้วดึงหน้าจอเดิมกลับมาด้วยคำสั่ง `tmux attach -t ocr` *(ถ้าขึ้น `can't find session: ocr` แปลว่าห้องเก่าปิดไปแล้ว ให้สร้างใหม่ด้วย `tmux new -s ocr` แล้วเข้าโฟลเดอร์ + `source .venv/bin/activate`)*
2. หากงานเก่ารันจบแล้ว (กลับมาที่ prompt `(.venv) toonsmith@water:~/gprocurement-ocr$`) สามารถแก้ `nano urls.txt` เพิ่มหมวดใหม่แล้วสั่ง `python run.py` ซ้ำในห้องเดิมได้ทันที จากนั้นกด **`Ctrl+B`** -> **`D`** เพื่อ detach อีกครั้ง
3. หากต้องการเลื่อนดู log ย้อนหลังในหน้าจอ `tmux`: กด **`Ctrl+B`** แล้วปล่อย จากนั้นกด **`[`** แล้วใช้ลูกศรขึ้น/ลง หรือ PageUp/PageDown (กด **`q`** เพื่อออกจากโหมดเลื่อนดู)

**ตารางคำสั่ง `tmux` ที่ใช้บ่อย**

| คำสั่ง / ปุ่มลัด | หน้าที่การทำงาน |
|---|---|
| `tmux new -s ocr` | สร้างห้องใหม่ชื่อ `ocr` |
| `tmux ls` | ดูรายชื่อห้อง `tmux` ที่เปิดค้างอยู่ทั้งหมด |
| `tmux attach -t ocr` | กลับเข้าไปดูหน้าจอห้อง `ocr` เดิม |
| `Ctrl+B` (ปล่อย) แล้วกด `D` | ออกจากห้องโดยให้งานยังรันต่อในพื้นหลัง (Detach) |
| `Ctrl+B` (ปล่อย) แล้วกด `[` | เข้าโหมดเลื่อนดูข้อความย้อนหลัง (กด `q` เพื่อออก) |
| `Ctrl+C` *(ในห้อง tmux)* | หยุดสคริปต์ `run.py` อย่างปลอดภัย (ไฟล์ที่ทำแล้วและ checkpoint ไม่หาย) |
| `exit` *(ในห้อง tmux)* | ปิดห้อง `tmux` ทิ้งถาวรเมื่อใช้งานเสร็จแล้ว |
| `tmux kill-session -t ocr` | สั่งปิดห้อง `ocr` จากนอก `tmux` |

#### วิธีที่ B: ใช้ `nohup` (รันคำสั่งเดียวจบ ไม่ต้องจำปุ่มลัด)

```bash
cd /home1/toonsmith/gprocurement-ocr
mkdir -p logs
nohup .venv/bin/python run.py > logs/nohup.out 2>&1 &
```

เช็กว่าเริ่มทำงานแล้ว (ดูสักครู่แล้วกด `Ctrl+C` เพื่อออกจากหน้าจอ log — **ไม่ทำให้งานหยุด**):

```bash
tail -f logs/run.log
```

เช็กภายหลังว่ายังทำงานอยู่หรือไม่:

```bash
pgrep -af run.py
```
*(ถ้าไม่แสดงบรรทัดใดเลย แปลว่างานรันจบครบแล้ว ให้ดูสรุปท้ายไฟล์ด้วย `tail -n 25 logs/run.log`)*

---

## 7. การจัดการเอกสารขนาดใหญ่ 100–300+ หน้า (Chunking & Auto-Resume)

แม้ Typhoon OCR แบบอัปโหลด PDF จะจำกัดจำนวนหน้าต่อครั้ง แต่ระบบนี้ออกแบบให้รองรับหนังสือหนา 100–300+ หน้า (เช่น คู่มือราคากลางงานก่อสร้าง) ได้อย่างเสถียรด้วย 4 กลไก:

1. **ส่งภาพทีละ 1 หน้า:** `pypdfium2` แปลง PDF เป็น PNG ทีละหน้า (ย่อด้านยาวสุดไม่เกิน `1800px` ตามมาตรฐาน Typhoon OCR) แล้วลบไฟล์ PNG ทันทีหลัง OCR หน้านี้เสร็จ จึงไม่ติดลิมิต 50 หน้าต่อครั้งและไม่กินพื้นที่ `/tmp`
2. **แบ่งชุดละ 50 หน้า + คืน RAM (`OCR_CHUNK_SIZE=50`, `OCR_CHUNK_COOLDOWN=15.0`):** ทุกจบชุด 50 หน้า ระบบจะปิดและเปิดเอกสารใน `pypdfium2` ใหม่เพื่อคืนหน่วยความจำ cache แล้วพัก 15 วินาทีก่อนขึ้นชุดถัดไป
3. **Checkpoint รายหน้า + ทำต่ออัตโนมัติ (`OCR_CHECKPOINT_RESUME=true`):**
   - ทุกหน้าที่ OCR สำเร็จจะบันทึกทันทีลง `state/checkpoints/<uuid>/page_0001.md`, `page_0002.md`, ...
   - หากเกิดเน็ตหลุด, API timeout หรือเซิร์ฟเวอร์รีสตาร์ทที่หน้า 187 เมื่อรัน `python run.py` ใหม่ ระบบจะอ่านหน้า 1–186 จาก checkpoint และส่ง API ต่อตั้งแต่หน้า 187 ทันที (ไม่เสียโควตาซ้ำ)
   - เมื่อครบทุกหน้าและเขียนไฟล์ `.md` ปลายทางสำเร็จแล้ว ระบบจะลบโฟลเดอร์ checkpoint ของไฟล์นั้นทิ้งอัตโนมัติ
4. **เลือกโหมดไฟล์ผลลัพธ์ได้ (`OCR_SPLIT_OUTPUT`):**
   - `OCR_SPLIT_OUTPUT=false` *(ค่าเริ่มต้น)*: รวมทุกหน้าเป็นไฟล์ `.md` 1 ไฟล์
   - `OCR_SPLIT_OUTPUT=true`: หากเอกสารเกิน 50 หน้า จะแยกไฟล์เป็นส่วนละไม่เกิน 50 หน้า เช่น `..._part01_p001-050.md`, `..._part02_p051-100.md` พร้อมสร้างไฟล์สารบัญหลัก 1 ไฟล์ที่เชื่อมลิงก์ไปยังทุกส่วน

### การประมาณเวลาในการประมวลผล (อ้างอิง `OCR_PAGE_DELAY=3.2` + เวลาตอบกลับ API ~3–5 วินาที/หน้า)

| ขนาดเอกสาร | จำนวนชุด (Chunk 50 หน้า) | เวลาโดยประมาณ |
|---|---:|---:|
| 5 หน้า (กฎกระทรวงทั่วไป) | 1 ชุด | ~30–45 วินาที |
| 50 หน้า | 1 ชุด | ~6–7 นาที |
| 150 หน้า | 3 ชุด (พัก 2 ครั้ง) | ~18–22 นาที |
| 300 หน้า (คู่มือราคากลางฉบับใหญ่) | 6 ชุด (พัก 5 ครั้ง) | ~35–45 นาที |

---

## 8. ระบบตรวจจับและข้ามเอกสารที่ยกเลิก

ระบบตรวจสอบใน `src/cancelled.py` จะทำงาน **ก่อนดาวน์โหลด PDF** เพื่อไม่ให้เสียทั้ง bandwidth และโควตา Typhoon OCR

### เงื่อนไขที่ระบบระบุว่าเป็น "เอกสารยกเลิก" (ข้ามทันที)
1. **รูปแบบขีดฆ่าใน HTML:** พบแท็ก `<s>`, `<del>`, `<strike>`, inline CSS `text-decoration: line-through` หรือ CSS class `line-through` / `strikethrough` ครอบข้อความชื่อเรื่อง
2. **แท็กสถานะในวงเล็บ/วงเล็บเหลี่ยม (ในชื่อเรื่องหรือชื่อไฟล์):** เช่น `(ยกเลิก)`, `[ยกเลิก]`, `(ยกเลิกแล้ว)`, `(ถูกยกเลิก)`, `(ยกเลิกทั้งฉบับ)`, `(ยกเลิกการใช้งาน)`, `(ยกเลิกโดย...)`, `(ยกเลิกตาม...)`, `(Cancelled)`, `[Cancelled]`
3. **วลีสถานะชัดเจน:** เช่น `ยกเลิกแล้ว`, `ถูกยกเลิก`, `ยกเลิกการใช้งาน`, `ยกเลิกทั้งฉบับ`, `สิ้นผลบังคับใช้`
4. **ป้ายท้ายชื่อเรื่องหลังตัวคั่น:** เช่น `... พ.ศ. 2560 - ยกเลิก` หรือ `... พ.ศ. 2560 : ยกเลิก`

### การป้องกันการข้ามผิดพลาด (False Positive Protection)
เอกสารฉบับใหม่ที่ยังมีผลบังคับใช้แต่มีคำว่า "ยกเลิก" อยู่ในเนื้อชื่อเรื่องจะ **ไม่ถูกข้าม** เช่น:
- *"ยกเลิกประกาศคณะกรรมการนโยบายการจัดซื้อจัดจ้าง เรื่อง ..."*
- *"ประกาศกรมบัญชีกลาง เรื่อง ยกเลิกหนังสือเวียน ว 452"*
- *"กฎกระทรวงยกเลิกกฎกระทรวง..."*
- *"ซักซ้อมความเข้าใจกรณีการยกเลิกสัญญาและการบอกเลิกสัญญา"*

### หลักฐานที่ระบบบันทึกไว้เมื่อข้าม
1. บันทึกใน `state/processed.json` ด้วย `"status": "skipped_cancelled"`, ชื่อเรื่อง, หมวด, ลิงก์ PDF ต้นฉบับ, เหตุผล (`reason`) และวันที่พบ (`detected_at`)
2. อัปเดตตารางสรุปรวมทุกหมวดลงใน **`output/CANCELLED_INDEX.md`** อัตโนมัติ (สามารถสั่งสร้างตารางใหม่ได้ทุกเมื่อด้วย `python run.py --rebuild-cancelled-index`)

---

## 9. โครงสร้างไฟล์ผลลัพธ์ `.md` และไฟล์สถานะ `processed.json`

### การตั้งชื่อไฟล์ผลลัพธ์
- จัดเก็บแยกตามหมวดใน `output/<category>/`
- ตัดความยาวชื่อไฟล์ตาม **จำนวนไบต์ UTF-8 ไม่เกิน 160 ไบต์** (เพราะอักษรไทยใช้ 3 ไบต์/ตัวอักษร ป้องกัน error `Errno 36: File name too long` บนระบบไฟล์ Linux ที่จำกัด 255 ไบต์)
- ต่อท้ายด้วยรหัสสั้น 8 ตัวแรกของ UUID เช่น `กฎกระทรวงกำหนดการกระทำอันมีลักษณะเป็นการทิ้งงาน_พ.ศ._2569_5fa2c834.md` เพื่อรับประกันว่าชื่อไฟล์จะไม่มีทางซ้ำกัน

### รูปแบบเนื้อหาภายในไฟล์ `.md`
ทุกไฟล์จะมีส่วนหัว **YAML Frontmatter** สำหรับใช้ทำดัชนีค้นหา/RAG ตามด้วยเนื้อหาแต่ละหน้าที่คั่นด้วย `<!-- Page X / Total -->` และเส้นคั่น `---`:

```markdown
---
title: "กฎกระทรวงกำหนดการกระทำอันมีลักษณะเป็นการทิ้งงาน พ.ศ. 2569"
category: "ministerial_regulations"
uuid: "5fa2c834-2be0-4e7a-a1e5-dbd61f423219"
doc_no: ""
doc_date: "2026-07-27"
topic: "กฎ/ระเบียบ"
source_filename: "กฎกระทรวง_กฎกระทรวงกำหนดการกระทำอันมีลักษณะเป็นการทิ้งงาน พ.ศ. 2569.pdf"
source_url: "https://www.gprocurement.go.th/wps/wcm/connect/5fa2c834-..."
pages: 2
ocr_model: "typhoon-ocr"
processed_at: "2026-12-23T03:11:20+00:00"
---

# กฎกระทรวงกำหนดการกระทำอันมีลักษณะเป็นการทิ้งงาน พ.ศ. 2569
<!-- Page 1 / 2 -->
...เนื้อหาหน้า 1...
---
<!-- Page 2 / 2 -->
...เนื้อหาหน้า 2...
```

### สถานะใน `state/processed.json`

| ค่า `status` | ความหมาย | พฤติกรรมเมื่อสั่ง `python run.py` รอบถัดไป |
|---|---|---|
| `"done"` | ดาวน์โหลดและ OCR สำเร็จแล้ว | **ข้าม** อัตโนมัติ |
| `"skipped_cancelled"` | ตรวจพบว่าเป็นเอกสารยกเลิก | **ข้าม** อัตโนมัติ (มีชื่ออยู่ใน `CANCELLED_INDEX.md`) |
| `"failed"` | ล้มเหลวกลางคัน (เก็บ error และจำนวนครั้งไว้) | **ลองใหม่ให้อัตโนมัติ** (หากมี checkpoint จะต่อจากหน้าเดิม) |

> **วิธีบังคับให้ OCR ไฟล์ใดไฟล์หนึ่งใหม่:** เปิด `state/processed.json` แล้วลบ block ของ `<UUID>` นั้นออก (หรือเปลี่ยน `"status"` เป็น `"failed"`) แล้วสั่ง `python run.py` อีกครั้ง

---

## 10. การทดสอบ การบำรุงรักษา และการแก้ปัญหาที่พบบ่อย

### การรัน Unit Tests
ทดสอบตรรกะทั้งหมด (การอ่าน URL, การคัดกรองเอกสารยกเลิก, การแกะ pagination, การแปลงภาพด้วย `pypdfium2`, การแบ่งชุด 50 หน้า, checkpoint resume และความยาวชื่อไฟล์ภาษาไทย) โดยไม่เรียก API จริง:
```bash
cd /home1/toonsmith/gprocurement-ocr
source .venv/bin/activate
python -m unittest discover -s tests -v
```

### การอัปเดตโค้ดเวอร์ชันใหม่จาก GitHub
```bash
cd /home1/toonsmith/gprocurement-ocr
git pull
```
*(หากมีไฟล์ใน `output/` หรือ `state/processed.json` ที่แก้บนเครื่อง Seedhost แล้วชนกับ GitHub ให้สำรองไฟล์เดิมก่อน หรือดึงเฉพาะโค้ด)*

### ตารางการแก้ปัญหาที่พบบ่อย (Troubleshooting)

| อาการ / ข้อความผิดพลาด | สาเหตุ | วิธีแก้ไข |
|---|---|---|
| `ModuleNotFoundError: No module named 'requests'` | ยังไม่ได้ activate `.venv` | รัน `source .venv/bin/activate` หรือเรียกผ่าน `.venv/bin/python run.py` |
| `Missing valid TYPHOON_API_KEY in .env` | ยังไม่ได้สร้าง `.env` หรือยังเป็นค่าตัวอย่าง | `cp .env.example .env` แล้วแก้ใส่ `TYPHOON_API_KEY` จริงใน `nano .env` |
| `Another gprocurement-ocr instance is already running` | มี `run.py` อีกตัวกำลังทำงานอยู่ (ติด `state/run.lock`) | เช็กด้วย `pgrep -af run.py` รอให้ตัวเดิมจบก่อน หรือหยุดตัวเก่าด้วย `kill <PID>` |
| `Typhoon OCR error ... 429` / Rate Limit | เรียก API ถี่เกิน 20 req/min | ระบบจะ retry + backoff ให้อัตโนมัติ หากเจอบ่อยให้เพิ่ม `OCR_PAGE_DELAY=4.0` และ `OCR_CHUNK_COOLDOWN=20.0` ใน `.env` |
| `HTTPSConnectionPool ... Read timed out` | เว็บ `www.gprocurement.go.th` ตอบช้าชั่วคราว | ระบบ retry อัตโนมัติ 3 ครั้ง หากเน็ตช้ามากให้เพิ่ม `REQUEST_TIMEOUT=60` ใน `.env` |
| `Downloaded file ... is not a valid PDF` | ลิงก์บนเว็บต้นทางเสียหรือส่งหน้า error HTML กลับมา | ระบบจะข้ามและบันทึก `"status": "failed"` ไว้โดยไม่ส่งเข้า OCR — ลองเปิด `pdf_url` ในเบราว์เซอร์เพื่อตรวจสอบ |
| `git pull` แจ้ง untracked files would be overwritten | มีไฟล์ใน `output/` หรือ `state/processed.json` สร้างไว้ก่อน pull | ย้าย/ลบไฟล์ทดสอบเดิมก่อนแล้วค่อย `git pull` (เช่น `rm -rf output state/processed.json && git pull`) |
| วางข้อความใน SSH / `nano` ด้วย `Ctrl+V` ไม่ได้ | โปรแกรม Terminal ใช้ปุ่มวางต่างจาก Windows ทั่วไป | ใช้ **คลิกขวา**, `Ctrl+Shift+V` หรือ `Shift+Insert` แทน |
