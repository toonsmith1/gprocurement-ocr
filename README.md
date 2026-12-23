# gprocurement-ocr

สคริปต์ Python อัตโนมัติสำหรับดึงไฟล์ PDF กฎ/ระเบียบ จาก `www.gprocurement.go.th` (รองรับหลายหมวดผ่าน `urls.txt` และไล่ Pagination ครบทุกหน้า) แล้วแปลงเป็นไฟล์ Markdown (`.md`) ด้วย **Typhoon OCR API**

ออกแบบมาให้รันนิ่งๆ บน Shared Hosting เช่น **Seedhost.eu** (`Python 3.10+`, ไม่มีสิทธิ์ `root`/`sudo`, ไม่ต้องติดตั้ง `poppler-utils`)

## จุดเด่น
- **ไม่ต้องใช้ Poppler / Playwright:** ใช้ `pypdfium2` (wheel สำเร็จรูป ~4 MB รองรับ Python 3.10+) แปลง PDF เป็น PNG ทีละหน้า แล้วส่งเข้า `typhoon-ocr` โดยตรง
- **รองรับหลายหมวด & Pagination อัตโนมัติ:** ไล่หน้าถัดไปครบทุกหน้าด้วย `urllib.parse.urljoin` พร้อมระบบป้องกัน pagination loop
- **กันโหลดซ้ำ/กัน OCR ซ้ำ:** ใช้ WCM `<UUID>` เป็น key เก็บใน `state/processed.json` แบบ atomic write (หยุดกลางคันแล้วรันใหม่ทำต่อได้ทันที)
- **กรองเอกสารที่ยกเลิกอย่างแม่นยำ:** ตรวจจับทั้งรูปแบบข้อความ เช่น `(ยกเลิก)`, `[ยกเลิก]`, `ยกเลิกแล้ว`, `(ยกเลิกโดย...)` และ HTML strikethrough (`<s>`, `<del>`, `line-through`) โดย **ไม่ข้าม** เอกสารฉบับใหม่ที่ชื่อขึ้นต้นด้วย "ยกเลิก..." และบันทึกหลักฐานลง `state/processed.json` (`"status": "skipped_cancelled"`) + ตารางสรุปใน `output/CANCELLED_INDEX.md`
- **สุภาพต่อเว็บต้นทางและ API:** หน่วงเวลาสุ่ม 2–5 วินาทีระหว่าง request และหน่วงระหว่างหน้า OCR พร้อม retry + backoff อัตโนมัติ

## โครงสร้างโปรเจ็ค
```text
gprocurement-ocr/
├── run.py                  # สคริปต์หลัก รันคำสั่งเดียวจบ
├── urls.txt                # รายการ URL หมวดเอกสาร (1 URL ต่อ 1 บรรทัด)
├── requirements.txt        # Dependencies (pure wheels ไม่ต้องใช้ sudo/poppler)
├── .env.example            # ตัวอย่างไฟล์ตั้งค่า
├── .gitignore
├── src/
│   ├── config.py           # โหลดค่าจาก .env
│   ├── urls_loader.py      # อ่าน urls.txt และตั้งชื่อโฟลเดอร์หมวด
│   ├── crawler.py          # ดึงหน้า HTML, ไล่ pagination, โหลด PDF
│   ├── cancelled.py        # ตรวจจับเอกสารที่ยกเลิก
│   ├── ocr.py              # แปลง PDF -> PNG (pypdfium2) -> Typhoon OCR -> .md
│   └── state.py            # จัดการ state/processed.json และ output/CANCELLED_INDEX.md
├── tests/
│   └── test_pipeline.py    # Unit tests
├── output/                 # ผลลัพธ์ .md แยกตามโฟลเดอร์หมวด + CANCELLED_INDEX.md
├── state/                  # state/processed.json
├── tmp_pdfs/               # PDF ชั่วคราว (ลบอัตโนมัติถ้า KEEP_PDF=false)
└── logs/                   # logs/run.log
```

## การติดตั้ง (บน Seedhost.eu หรือเครื่องทั่วไป)

```bash
cd /home1/toonsmith/gprocurement-ocr
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

สร้างไฟล์ `.env` จากตัวอย่าง แล้วใส่ `TYPHOON_API_KEY`:

```bash
cp .env.example .env
nano .env
```

## การใช้งาน

### 1. ทดสอบดึงรายการและ Pagination ก่อน (ไม่โหลด PDF / ไม่เรียก OCR)
```bash
python run.py --dry-run
```

### 2. ทดสอบรันจริงแบบจำกัดจำนวน (เช่น 2 ไฟล์แรก)
```bash
python run.py --limit 2
```

### 3. รันเต็มรูปแบบทั้งหมดตาม `urls.txt`
```bash
python run.py
```

### ตัวเลือกเสริม (CLI Flags)
| Flag | คำอธิบาย |
|---|---|
| `--dry-run` | ดึงรายการและไล่ทุกหน้าเพื่อแสดงผลเท่านั้น ไม่โหลด PDF ไม่เรียก OCR และไม่แก้ `state/processed.json` |
| `--limit N` | จำกัดจำนวน PDF ใหม่ที่จะดาวน์โหลดและ OCR ในรอบนั้นไม่เกิน `N` ไฟล์ |
| `--urls PATH` | ระบุไฟล์ URL อื่นแทน `urls.txt` |
| `--env PATH` | ระบุไฟล์ `.env` อื่น |
| `--rebuild-cancelled-index` | สร้าง `output/CANCELLED_INDEX.md` ใหม่จาก `state/processed.json` |
| `-v`, `--verbose` | แสดง debug log แบบละเอียด |

## รูปแบบไฟล์ `urls.txt`
- 1 URL ต่อ 1 บรรทัด (ข้ามบรรทัดว่างและบรรทัดที่ขึ้นต้นด้วย `#`)
- ระบบจะสร้างชื่อหมวดจากส่วนท้ายของ URL อัตโนมัติ (เช่น `ministerial_regulations`)
- หรือกำหนดชื่อโฟลเดอร์หมวดเองได้ด้วยเครื่องหมาย `|` เช่น:
  ```text
  # กฎกระทรวง
  https://www.gprocurement.go.th/wps/portal/egp/Regulation/ministerial_regulations/
  # กำหนดชื่อโฟลเดอร์เอง
  circular_letters | https://www.gprocurement.go.th/wps/portal/egp/Regulation/circular_letter/
  ```

## การตั้งค่าใน `.env`
- `TYPHOON_API_KEY`: API Key จาก OpenTyphoon (`https://opentyphoon.ai`)
- `KEEP_PDF`: `false` (ค่าเริ่มต้น — ลบ PDF ชั่วคราวหลังแปลง `.md` เสร็จ) หรือ `true` (เก็บไว้ใน `tmp_pdfs/<category>/`)
- `REQUEST_DELAY_MIN` / `REQUEST_DELAY_MAX`: ช่วงเวลาหน่วงสุ่มระหว่าง request ไปยัง `gprocurement.go.th` (ค่าเริ่มต้น `2.0`–`5.0` วินาที)
- `OCR_PAGE_DELAY`: เวลาหน่วงระหว่างแต่ละหน้าเมื่อส่ง Typhoon OCR API (ค่าเริ่มต้น `3.2` วินาที เพื่อให้ไม่เกิน limit 20 req/min)
- `OCR_CHUNK_SIZE` / `OCR_CHUNK_COOLDOWN`: สำหรับเอกสารใหญ่ 100–300 หน้า (เช่น คู่มือราคากลาง) ระบบจะแบ่งทำทีละชุดไม่เกิน `50` หน้า (`OCR_CHUNK_SIZE=50`), ปิด-เปิด PDFium ใหม่เพื่อคืน RAM และพักหน่วง `15` วินาทีระหว่างชุด (`OCR_CHUNK_COOLDOWN=15.0`)
- `OCR_CHECKPOINT_RESUME`: `true` (ค่าเริ่มต้น) บันทึกผลทีละหน้าลง `state/checkpoints/<uuid>/` หากสะดุดกลางทางที่หน้า 180 รันใหม่จะเริ่มต่อหน้า 181 ทันที ไม่เสียโควตาทำซ้ำ
- `OCR_SPLIT_OUTPUT`: `false` (ค่าเริ่มต้น — รวมทุกหน้าเป็น `.md` 1 ไฟล์) หรือ `true` (แยกไฟล์ `.md` เป็นส่วนละไม่เกิน `OCR_CHUNK_SIZE` หน้า เช่น `..._part01_p001-050.md` พร้อมไฟล์สารบัญรวมลิงก์ทุกส่วน)
- `PDF_RENDER_DPI` / `PDF_MAX_IMAGE_DIM`: ความละเอียดและขนาดด้านยาวสุดของภาพที่ render ด้วย `pypdfium2` (ค่าเริ่มต้น `200` DPI / สูงสุด `1800` px ตามคำแนะนำของ Typhoon OCR)
