# Smart Order — ร้านครัวนนท์

เว็บแอป Responsive: **Python / Django + FastAPI + WebSocket + PostgreSQL**

## อัปเดตล่าสุดสำหรับทีม

- ลูกค้าดูสถานะอาหารได้: รอทำ → กำลังทำ → พร้อมเสิร์ฟ → เสิร์ฟแล้ว
- เพิ่มตัวเลขแจ้งเตือนให้หน้าร้านและครัว
- กดเลือกอาหารได้ทั้งการ์ด
- แยกวัตถุดิบกับเมนูเป็นคนละแท็บ มีหมวดหมู่ ค้นหา และกรองของหมด
- เจ้าของร้านเพิ่มหมวดและจัดหมวดวัตถุดิบได้ ครัวใช้ข้อมูลร่วมกัน

เพื่อนที่มีฐานข้อมูลเดิม ให้รันคำสั่งอัปเกรดหมวดวัตถุดิบด้านล่างก่อนใช้งาน

ชิ้นงานออกแบบและตรวจรับ TASK-02: [เริ่มอ่านที่ docs/task-02/README.md](docs/task-02/README.md) (Architecture, ERD/3NF, Dictionary, RBAC, OpenAPI/WS, ผลทดสอบและชุดทบทวนทีม)

- Django Templates แสดงหน้าลูกค้า หน้าร้าน ครัว และเจ้าของร้าน
- FastAPI ให้บริการ API, JWT/RBAC และตรรกะธุรกิจ
- WebSocket อัปเดตสถานะคิวแบบเรียลไทม์
- PostgreSQL 16 เก็บข้อมูล ใช้ schema ธุรกิจเดิม
- Nginx รวมหน้าเว็บ API และ WebSocket ที่ http://localhost:8000

## เริ่มระบบใน VS Code

ต้องมี Docker Desktop ที่เปิดทำงานอยู่

1. เปิดโฟลเดอร์นี้ใน VS Code
2. คัดลอก `.env.example` เป็น `.env` หากยังไม่มี
3. ตั้ง `JWT_SECRET` และ `DJANGO_SECRET_KEY` เป็นข้อความสุ่มคนละค่า
4. รัน:

```powershell
docker compose up -d --build
docker compose exec backend python seed.py
```

คำสั่ง seed ใช้กับฐานเดโมใหม่เท่านั้น ถ้ามีข้อมูลแล้วจะไม่เขียนทับ
อย่าใช้ `--reset` หรือ `docker compose down -v` กับข้อมูลที่ต้องเก็บ

หากอัปเดตจากรุ่นที่มีตารางวัตถุดิบอยู่แล้ว ให้เพิ่มหมวดวัตถุดิบโดยไม่ล้างข้อมูล:

```powershell
docker compose exec backend python migrate_ingredient_categories.py
docker compose restart backend frontend
```

รันซ้ำได้ หมวดที่เจ้าของเลือกไว้ สถานะวัตถุดิบ ราคา และประวัติออเดอร์ยังคงเดิม

เปิด http://localhost:8000/login
บัญชีเดโม owner / front1 / front2 / kitchen1 / kitchen2 รหัส demo1234

| URL | หน้าที่ |
|---|---|
| /login | เข้าสู่ระบบพนักงาน |
| /front | พนักงานหน้าร้าน |
| /kitchen | แม่ครัว |
| /owner | เจ้าของร้าน |
| /order?t=TOKEN | ลูกค้าสั่งผ่าน QR รอบบิล |
| /t/T02 | QR โต๊ะแบบพิมพ์ติดโต๊ะ |
| /docs | OpenAPI ของ FastAPI |
| /health | ตรวจ API และ PostgreSQL |
| /health/frontend | ตรวจ Django |

## เปิดบนมือถือ

ใช้ Wi-Fi เดียวกัน ตั้ง `.env` เช่น:

```dotenv
PUBLIC_BASE_URL=http://192.168.1.50:8000
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,[::1],192.168.1.50
```

เปลี่ยน IP ให้ตรงเครื่องจริง แล้วรัน `docker compose up -d`
พิมพ์/เปิด QR ใหม่หลังเปลี่ยน PUBLIC_BASE_URL

## ตรวจและทดสอบ

```powershell
docker compose exec frontend python manage.py check
docker compose exec frontend python manage.py test pages
docker compose exec backend python -m pip install -r requirements-dev.txt
docker compose exec backend python -m pytest -q
```

ชุดทดสอบ backend เดิมสร้างและแก้ข้อมูลบิล ให้ใช้เฉพาะฐานเดโมหรือฐานทดสอบ

VS Code: กด Terminal > Run Task เลือก Smart Order: Start / Logs / Django check / Frontend tests / Stop
หากต้องใช้ Python บน host ให้สร้าง `.venv` และติดตั้ง requirements ของ frontend/backend

## โครงสร้าง

- `frontend/` — Django project, pages, templates และ static
- `backend/` — FastAPI, WebSocket, services, seed และ tests
- `db/schema.sql` — PostgreSQL schema
- `gateway/default.conf` — Nginx สำหรับ HTTP / API / WebSocket / static
- `.vscode/` — การตั้งค่าและคำสั่งสำหรับ VS Code
- `docs/ARCHITECTURE.md` — การเชื่อมต่อและขอบเขตการย้ายระบบ

ฐานข้อมูลธุรกิจเป็นของ FastAPI ไม่ต้องรัน Django migrate และไม่สร้าง SQLite

ดู log: `docker compose logs --tail=100 frontend backend gateway`
หยุด: `docker compose stop`
Adminer (เฉพาะเครื่อง): `docker compose --profile tools up -d adminer` แล้วเปิด http://localhost:8080

สาขา dev รวม Django/FastAPI, UI, เมนูเลือกวัตถุดิบ และชิ้นงาน TASK-02
เอกสารผลตรวจ TASK-02 บันทึกสถานะ ณ เวลาจัดทำ; ผลทบทวนของสมาชิกแต่ละคนยังรออยู่ตาม REVIEW.md
โฟลว์เป้าหมายที่ยังไม่ได้พัฒนา เช่น รับเงินบางส่วนและรอเคลียร์ ระบุ planned ไว้ในเอกสาร ไม่ถือว่าใช้งานจริงแล้ว
