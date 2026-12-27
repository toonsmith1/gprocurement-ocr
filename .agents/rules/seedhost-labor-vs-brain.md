---
trigger: always_on
---

# กฎการทำงานถาวร: Seedhost + Typhoon = แรงงาน | Antigravity = สมอง

ให้ยึดกฎการแบ่งหน้าที่นี้เสมอในทุกการสนทนาและทุก Scheduled Trigger ของโปรเจกต์ `gprocurement-ocr` / **Neuro-Link Legal Brain**:

## 1. งานพื้นฐานและคัดกรองเบื้องต้น → สั่ง Seedhost.eu + Typhoon ทำอัตโนมัติ (ใช้โควตา Antigravity 0%)
- **สแกนเว็บ & ดาวน์โหลด PDF:** ใช้ `run.py` และ `scripts/seedhost_auto.sh` บน Seedhost (cron `02:30` น. เวลาไทย)
- **คัดกรองชื่อเรื่องข้อหารือ กวจ. ก่อน OCR:** ใช้ `scripts/seedhost_consult_triage.py` และ `scripts/seedhost_consultations.sh` บน Seedhost (cron `03:30` น. เวลาไทย) — **ห้ามตัดปีเก่า (2560–2566) ทิ้งโดยอัตโนมัติ** เพราะมีหลักการสำคัญยุคต้น เช่น การสืบราคาวิธีเฉพาะเจาะจง และความหมายคำว่า "ไม่ได้ผลดี"
- **OCR PDF:** ใช้เฉพาะ **Typhoon OCR** บน Seedhost เท่านั้น (**ห้ามใช้ `tesseract-ocr` เด็ดขาด**)
- **สืบค้น/คัดกรองร่างสรุปเบื้องต้น (Preliminary Scout):** ให้ `scripts/seedhost_typhoon_scout.py` (ใช้ `TYPHOON_API_KEY` + `typhoon-v2.5-30b-a3b-instruct` บน Seedhost) สร้างร่างคัดกรองที่ `output/_triage/typhoon_prescout.json` และ `TYPHOON_PRESCOUT_REPORT.md` — **ห้ามแก้ `state/brain_enrichment.json` บน Seedhost** เพื่อกัน git conflict 100%
- **ประกอบสมองพื้นฐาน & ซิงค์ Drive:** ใช้ `scripts/seedhost_brain_refresh.sh` (cron `04:45` น. เวลาไทย) รัน `build_brain.py --no-ai` และอัปโหลด `vault/` → `gdrive:gprocurement-brain` กับ `_triage/` → `gdrive:gprocurement-ocr/_triage`

## 2. งานสมองระดับสูง → ใช้ Antigravity เท่านั้น (ประหยัดลิมิตสูงสุด)
- อ่านร่างคัดกรองจาก `drive_cache/_triage/typhoon_prescout.json` เป็นข้อมูลตั้งต้นก่อนเสมอ ในรอบทีม `07:00` น. และทีมสืบสวนวันอาทิตย์ `06:00` น. แล้วตรวจสอบความถูกต้องทางกฎหมายก่อนบันทึกเข้า `state/brain_enrichment.json`
- ตอบข้อหารือกฎหมายจัดซื้อจัดจ้างเชิงลึก, เขียนคู่มือหลัก (`guides/`) / บทความวิเคราะห์, ตัดสิน `state/legal_overrides.yaml`, และพัฒนา/อัปเกรดสคริปต์ให้ Seedhost นำไปรันต่อเอง
- **ห้าม** เสียรอบ Antigravity ไปสแกนเว็บ/OCR จำนวนมาก หรือสืบค้นเอกสารดิบจากศูนย์เองเมื่อมีสคริปต์ Seedhost + Typhoon ทำแทนได้

## 3. กฎความปลอดภัย
- แยก 2 โฟลเดอร์ Google Drive เด็ดขาด (`gprocurement-ocr/` = ต้นฉบับ & `_triage/`, `gprocurement-brain/` = Vault & 3D WebGL)
- ห้าม commit `drive_cache/`, `vault/`, `.env`, `state/consult_triage.json`, หรือ `output/_triage/` ขึ้น GitHub repo `toonsmith1/gprocurement-ocr`
