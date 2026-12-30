# 📘 คู่มือการใช้งาน Neuro-Link Legal Brain (สำหรับผู้ใช้งานทั่วไป & MCP)

คู่มือฉบับนี้จัดทำขึ้นสำหรับ **เจ้าหน้าที่พัสดุ นักกฎหมาย ผู้ปฏิบัติงาน และนักพัฒนาทั่วไป** ที่ต้องการใช้งานคลังความรู้กฎหมายจัดซื้อจัดจ้างภาครัฐของไทย (**Neuro-Link Legal Brain**) ซึ่งสามารถเลือกใช้งานได้ 3 รูปแบบฟรี 100% โดยไม่จำเป็นต้องมี API Key ใดๆ:

1. **🌐 ใช้งานออนไลน์ผ่านเว็บทันที** — ไม่ต้องติดตั้งโปรแกรม
2. **🗂️ เปิดใช้งานบนคอมพิวเตอร์ด้วย Obsidian** — สืบค้นออฟไลน์และจดโน้ตเพิ่มเติมได้
3. **🔌 เชื่อมต่อกับ AI ส่วนตัวผ่าน MCP Server** — ให้ AI (Antigravity, Claude, Cursor ฯลฯ) ตอบคำถามกฎหมายจากฐานข้อมูลจริงโดยไม่อ้างกฎหมายที่ถูกยกเลิก

---

## 1. 🌐 ใช้งานออนไลน์ผ่านเว็บ (3D WebGL Observatory)

เหมาะสำหรับผู้ที่ต้องการสืบค้นกฎหมายอย่างรวดเร็วทันทีผ่านคอมพิวเตอร์ แท็บเล็ต หรือมือถือ

### ช่องทางเข้าใช้งาน
🔗 **https://toonsmith1.github.io/gprocurement-brain/**

### วิธีใช้งานเบื้องต้น
1. **ค้นหากฎหมายทันที (Search Bar):**
   - พิมพ์ **เลขที่หนังสือเวียน** เช่น `ว 420`, `ว 738`, `ว 126`
   - พิมพ์ **มาตรา** เช่น `มาตรา 56`, `มาตรา 97`, `มาตรา 103`
   - พิมพ์ **คำสำคัญ** เช่น `งานก่อสร้าง`, `ทิ้งงาน`, `บอกเลิกสัญญา`, `e-market`
2. **อ่านสถานะกฎหมายจากสีของจุด (Legal Lifecycle Status):**
   - 🟢 **Active (สีเขียว):** กฎหมาย/หนังสือเวียนที่ยังมีผลบังคับใช้ปัจจุบัน
   - 🟡 **Amended (สีเหลือง):** กฎหมายที่มีฉบับแก้ไขเพิ่มเติมภายหลัง (กดดูสายการแก้ไขเพิ่มเติมได้)
   - 🔴 **Superseded / Cancelled (สีแดง):** กฎหมายหรือหนังสือเวียนที่ถูกยกเลิกหรือถูกแทนที่แล้ว (คลิกเพื่อดูว่าถูกยกเลิกโดยฉบับใด)
3. **ดูรายละเอียดและไล่สายความเชื่อมโยง (Synapses):**
   - คลิกที่โหนดเอกสารใดก็ได้เพื่อเปิดแผงข้อมูลด้านข้าง อ่าน **สรุปสาระสำคัญ 1 บรรทัด**, **ประเด็นสำคัญ**, **ข้อควรระวังสำหรับเจ้าหน้าที่พัสดุ** และคลิกลิงก์ข้ามไปยังมาตรา/หนังสือเวียน/คำวินิจฉัยอุทธรณ์ที่เกี่ยวข้องได้ทันที

---

## 2. 🗂️ เปิดใช้งานแบบออฟไลน์ด้วย Obsidian

เหมาะสำหรับผู้ที่ต้องการคลังความรู้ติดเครื่อง สืบค้นเร็วแบบออฟไลน์ หรือจดโน้ต/ทำบุ๊กมาร์กส่วนตัวเพิ่มเติม

### ขั้นตอนการติดตั้ง (ใช้เวลาไม่เกิน 2 นาที)
1. ดาวน์โหลดและติดตั้งโปรแกรม **Obsidian** (ฟรี) จาก [https://obsidian.md](https://obsidian.md)
2. ดาวน์โหลดคลังความรู้ `gprocurement-brain` (เลือก 1 วิธี):
   - **วิธีที่ A (แนะนำ — อัปเดตข้อมูลใหม่ได้ง่าย):**
     ```bash
     git clone https://github.com/toonsmith1/gprocurement-brain.git
     ```
     *(วันถัดไปหากต้องการรับกฎหมายที่อัปเดตล่าสุด แค่พิมพ์ `git pull` ในโฟลเดอร์นี้)*
   - **วิธีที่ B (ดาวน์โหลดตรง ไม่ต้องใช้คำสั่ง):**
     เข้าไปที่ [github.com/toonsmith1/gprocurement-brain](https://github.com/toonsmith1/gprocurement-brain) → กดปุ่ม **Code** → **Download ZIP** แล้วแตกไฟล์
3. เปิดโปรแกรม **Obsidian** → เลือก **Open folder as vault** → เลือกโฟลเดอร์ `gprocurement-brain`

### จุดเริ่มต้นแนะนำใน Vault
- **`00_MOC/BRAIN_MAP.md`** — แผนที่ศูนย์รวมกฎหมายทั้งหมด แยกตามประเภท หัวข้อ มาตรา และปี พ.ศ.
- **`00_MOC/LEGAL_CHANGELOG.md`** — บันทึกประวัติกฎหมายที่ถูกยกเลิก แก้ไขเพิ่มเติม และแจ้งเตือนผลกระทบลูกโซ่
- **`02_บทวิเคราะห์และคู่มือ/`** — คู่มือสรุปหลักกฎหมายสำคัญและแนวคำพิพากษาศาลปกครองสูงสุด
- กด `Ctrl+G` (Windows) หรือ `Cmd+G` (macOS) เพื่อเปิด **Graph View** ดูแผนภาพความเชื่อมโยงทั้งหมด

---

## 3. 🔌 เชื่อมต่อกับ AI ส่วนตัวผ่าน MCP Server (`gprocurement-legal-brain`)

เหมาะสำหรับผู้ใช้งาน **Antigravity**, **Claude Desktop**, **Cursor**, **Windsurf** หรือ AI Client ที่รองรับมาตรฐาน **Model Context Protocol (MCP)** เพื่อให้ AI ดึงตัวบทกฎหมายจริงและตรวจสอบสถานะยกเลิกได้โดยตรง (**ฟรี 100% ไม่ต้องใช้ API Key ภายนอก**)

### สิ่งที่ต้องมีบนเครื่อง
- **Python 3.10 ขึ้นไป**
- **Git**

### ขั้นตอนที่ 1: ดาวน์โหลดโค้ด MCP Server และคลังความรู้
เปิด Terminal / PowerShell แล้วรันคำสั่งต่อไปนี้ในโฟลเดอร์เดียวกัน (เช่น `C:\ai-tools` หรือ `~/ai-tools`):

```bash
git clone https://github.com/toonsmith1/gprocurement-ocr.git
git clone https://github.com/toonsmith1/gprocurement-brain.git
```

### ขั้นตอนที่ 2: ติดตั้งแพ็กเกจของ MCP Server
```bash
cd gprocurement-ocr
python3 -m venv .venv
```

- **บน macOS / Linux:**
  ```bash
  source .venv/bin/activate
  pip install -r mcp_server/requirements.txt
  ```
- **บน Windows (PowerShell):**
  ```powershell
  .venv\Scripts\Activate.ps1
  pip install -r mcp_server\requirements.txt
  ```

### ขั้นตอนที่ 3: เพิ่มการตั้งค่าใน AI Client (โหมด Local Stdio)

นำ JSON ด้านล่างไปเพิ่มในไฟล์ตั้งค่า MCP ของโปรแกรมที่คุณใช้งาน:
- **Antigravity:** `~/.gemini/config/mcp_config.json` (หรือไปที่ *Plugins > Installed > MCP Servers > Copy Config File Path*)
- **Claude Desktop:** `claude_desktop_config.json`
- **Cursor:** `.cursor/mcp.json`

#### ตัวอย่างสำหรับ macOS / Linux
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

#### ตัวอย่างสำหรับ Windows
```json
{
  "mcpServers": {
    "gprocurement-legal-brain": {
      "command": "C:\\ai-tools\\gprocurement-ocr\\.venv\\Scripts\\python.exe",
      "args": ["-m", "mcp_server", "--transport", "stdio"],
      "env": {
        "PYTHONPATH": "C:\\ai-tools\\gprocurement-ocr",
        "BRAIN_DIR": "C:\\ai-tools\\gprocurement-brain"
      }
    }
  }
}
```

*(เปลี่ยนพาธ `/ABSOLUTE/PATH/TO/...` หรือ `C:\ai-tools\...` ให้ตรงกับตำแหน่งโฟลเดอร์จริงบนเครื่องของคุณ แล้วรีสตาร์ต AI Client)*

### ตัวอย่างหน้าจอการใช้งานจริงบน ChatGPT + MCP (`คลังกฎหมายพัสดุ`)
เมื่อเชื่อมต่อสำเร็จ สามารถพิมพ์ `@คลังกฎหมายพัสดุ` แล้วถามปัญหาจัดซื้อจัดจ้างเป็นภาษาไทยได้เลย AI จะค้นหาหนังสือเวียน กวจ. ที่เกี่ยวข้องและตรวจสอบสถานะการมีผลบังคับใช้ให้อัตโนมัติ:

<p align="center">
  <img src="images/chatgpt-mcp-demo.png" alt="ตัวอย่างการสอบถามกฎหมายจัดซื้อจัดจ้างผ่าน ChatGPT เชื่อมต่อ MCP Server" width="760" />
</p>

### ขั้นตอนที่ 4: ตัวอย่างคำถามที่ถาม AI ได้ทันที
เมื่อเชื่อมต่อสำเร็จ สามารถพิมพ์ถาม AI เป็นภาษาไทยได้เลย เช่น:
- *"หากเจ้าหนี้ผู้รับจ้างได้มีหนังสือโอนสิทธิ์เรียกร้องมายังหน่วยงาน เจ้าหน้าที่ต้องดำเนินการอย่างไร"*
- *"ช่วยตรวจสอบสถานะหนังสือเวียน ว 259 เรื่องนิยามงานก่อสร้าง ว่าปัจจุบันยังใช้ได้อยู่ไหม หรือมีฉบับใหม่มายกเลิกแล้ว"*
- *"ค้นหาหนังสือเวียนและคำวินิจฉัยอุทธรณ์ทั้งหมดที่เกี่ยวข้องกับมาตรา 56 พ.ร.บ.จัดซื้อจัดจ้างฯ"*
- *"สรุปหลักเกณฑ์การบอกเลิกสัญญาจ้างก่อสร้างตามมาตรา 103 วรรคหนึ่ง (3) จากหนังสือเวียนล่าสุด"*
- *"มีสินค้าอะไรบ้างที่กรมบัญชีกลางประกาศให้จัดซื้อด้วยวิธี e-market เพิ่มเติมล่าสุด"*

### การอัปเดตฐานข้อมูลกฎหมายให้เป็นปัจจุบัน
คลัง `gprocurement-brain` อัปเดตอัตโนมัติทุกเช้า คุณสามารถรับข้อมูลล่าสุดได้ตลอดเวลาด้วยคำสั่งเดียว:
```bash
cd /path/to/gprocurement-brain
git pull
```
*(MCP Server มีระบบ **Auto-reload** เมื่อ `git pull` เสร็จ AI จะเห็นข้อมูลใหม่ทันทีโดยไม่ต้องรีสตาร์ตเซิร์ฟเวอร์)*

---

## 4. 🌐 การเชื่อมต่อผ่าน ChatGPT Plugins / ใช้งานออนไลน์สำหรับทีม (Remote Streamable HTTP)

หากต้องการเชื่อมต่อกับ **ChatGPT (Web / App)** หรือเปิดเซิร์ฟเวอร์กลางให้ทีม/หน่วยงานใช้ร่วมกันผ่าน HTTPS URL:

```bash
MCP_AUTH_TOKEN="ตั้งรหัสผ่านที่ปลอดภัย" \
BRAIN_DIR="/path/to/gprocurement-brain" \
python3 -m mcp_server --transport streamable-http --host 0.0.0.0 --port 8000
```

- **MCP Endpoint:** `POST https://your-domain.example.com/mcp`
- **Health Check:** `GET https://your-domain.example.com/health`
- **วิธีเพิ่มใน ChatGPT (`chatgpt.com/plugins`):**
  1. ไปที่ **Plugins** → กด **+** (Add) → เลือก **Add custom MCP server**
  2. ตั้งชื่อ (เช่น `คลังกฎหมายพัสดุ`), อัปโหลดไอคอน (สามารถใช้ [logo_chatgpt_10kb.png](images/logo_chatgpt_10kb.png) ขนาด 8.4 KB ได้เลย) และวาง Server URL (`https://.../mcp`)
  3. กด **Create as a plugin** → ติดตั้งแล้วเรียกใช้งานในแชตด้วย `@คลังกฎหมายพัสดุ`
- **การเชื่อมต่อฝั่ง Client อื่นๆ (`mcp_config.json`):**
  ```json
  {
    "mcpServers": {
      "gprocurement-legal-brain": {
        "url": "https://your-domain.example.com/mcp"
      }
    }
  }
  ```

---

## 5. คำถามที่พบบ่อย (FAQ)

- **ต้องเสียค่า API หรือสมัครสมาชิกอะไรไหม?**  
  ไม่ต้องครับ ทั้งหน้าเว็บ 3D WebGL, Obsidian Vault และ MCP Server ทำงานแบบ Deterministic 100% บนฐานข้อมูลที่สร้างไว้แล้ว ใช้งานได้ฟรี
- **AI ที่เชื่อมต่อผ่าน MCP จะมั่วกฎหมายที่ถูกยกเลิกไปแล้วไหม?**  
  เครื่องมือใน MCP Server (`check_legal_status`, `resolve_legal_chain`, `search_legal_docs`) จะส่งสถานะกฎหมาย (`active` / `amended` / `superseded` / `cancelled`) พร้อมคำเตือนและฉบับที่นำมาใช้แทนกลับไปให้ AI ทุกครั้ง ช่วยลดโอกาสอ้างอิงกฎหมายเก่าอย่างมาก
- **นำไปใช้อ้างอิงทางกฎหมายได้ทันทีหรือไม่?**  
  เครื่องมือนี้จัดทำขึ้นเพื่อช่วยสืบค้นและลดเวลาทำงาน โปรดตรวจสอบความถูกต้องกับต้นฉบับประกาศในราชกิจจานุเบกษา หรือเว็บไซต์กรมบัญชีกลาง (`www.gprocurement.go.th`) เสมอ ก่อนดำเนินการที่มีผลผูกพันทางกฎหมาย
