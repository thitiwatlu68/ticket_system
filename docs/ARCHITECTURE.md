> บันทึกช่วงย้ายระบบเดิม: เอกสารสถาปัตยกรรมและสถานะล่าสุดอยู่ [ชุด TASK-02](task-02/README.md) หลังบันทึกนี้มีการปรับ UI และเมนูเลือกวัตถุดิบแล้ว ส่วนการรับเงิน/รอเคลียร์และฟังก์ชันที่เหลือแยก current/target ไว้ชัดเจนในชุดล่าสุด

# Smart Order: Django + FastAPI + WebSocket + PostgreSQL

ระบบนี้เป็นเว็บแอป Responsive แสดงหน้าเว็บด้วย Django Templates
และ Bootstrap/CSS/JavaScript ส่วน FastAPI รับผิดชอบ API, JWT/RBAC,
QR รอบบิล, ตรรกะธุรกิจ และ WebSocket ทั้งหมด ข้อมูลเก็บใน PostgreSQL

```mermaid
flowchart LR
    B[มือถือ / แท็บเล็ต / คอมพิวเตอร์] --> G[Nginx :8000]
    G -->|หน้าเว็บ /login /front /kitchen /owner /order| D[Django ASGI]
    G -->|/api/v1 และ /ws| A[FastAPI]
    G -->|/static| S[ไฟล์ CSS / JavaScript / ไอคอน]
    D -->|ตรวจ QR โต๊ะผ่าน API ภายใน| A
    A --> P[(PostgreSQL 16)]
    A -->|เหตุการณ์คิวผ่าน WebSocket| B
```

## ขอบเขตความรับผิดชอบ

| ส่วน | ที่อยู่ | หน้าที่ |
|---|---|---|
| Django | `frontend/config`, `frontend/pages` | URL หน้าเว็บและ Django views/templates |
| หน้าจอ | `frontend/templates`, `frontend/static` | Responsive UI ทั้งสี่บทบาท |
| FastAPI | `backend/app` | ตรวจสิทธิ์และทำงานกับข้อมูลธุรกิจ |
| PostgreSQL | `db/schema.sql` | ตาราง, constraints, trigger และยอดรวม |
| Gateway | `gateway/default.conf` | รวม HTTP และ WebSocket ไว้ที่ origin เดียว |

JavaScript ในหน้า Django เรียก `/api/v1` และ `/ws` ผ่าน origin เดียวกับหน้าเว็บ
จึงไม่ต้องเปิด CORS ข้ามโดเมน Django ไม่สร้าง users/session ของ Django ซ้ำกับ
บัญชีพนักงานใน FastAPI และไม่สร้างฐานข้อมูล SQLite เพิ่ม
การล็อกอิน JWT และการตรวจสิทธิ์ทุกการเปลี่ยนข้อมูลยังเป็นหน้าที่ของ FastAPI
เส้นทางหน้าเว็บเป็น UI shell; ข้อมูลจริงต้องผ่าน API ที่ตรวจสิทธิ์

## QR และคิว

1. พนักงานเปิดรอบบิลด้วย API
2. QR รอบบิลพาไป `/order?t=...` ซึ่ง Django render หน้าลูกค้า
3. QR โต๊ะแบบพิมพ์ `/t/T02` ให้ Django เรียก FastAPI เพื่อหารอบที่เปิดอยู่
4. ลูกค้าส่งออเดอร์ผ่าน API; FastAPI บันทึก PostgreSQL ก่อนส่ง WebSocket
5. การเปลี่ยนสถานะจานส่งไปยังครัว หน้าร้าน และรอบบิลที่เกี่ยวข้อง

WebSocket Hub ปัจจุบันอยู่ในหน่วยความจำของ FastAPI process เดียว
จึงตั้ง backend เป็นหนึ่ง worker หากต้องเพิ่มหลาย replica ต้องเพิ่ม message broker ก่อน

## ตั้งค่าและทดสอบ

- Django: `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_DEBUG`
- API: `JWT_SECRET`, ตัวแปร PostgreSQL, `PUBLIC_BASE_URL`
- `PUBLIC_BASE_URL` ต้องเป็นที่อยู่ gateway ที่มือถือเข้าได้
- เพิ่ม IP ของเครื่องลง `DJANGO_ALLOWED_HOSTS` เมื่อใช้มือถือใน Wi-Fi เดียวกัน
- ค่า secret จริงอยู่ใน `.env` ซึ่งถูก ignore; อย่าใส่ secret จริงในไฟล์ตัวอย่าง
- Nginx serve static ที่ Django สร้างด้วย `collectstatic`
- ไม่เปิดพอร์ต PostgreSQL และ FastAPI ออกสู่ host โดยตรง
- Adminer เป็น profile `tools` และเปิดเฉพาะ loopback

รันตรวจ Django: `docker compose exec frontend python manage.py check`

รันการทดสอบ Django: `docker compose exec frontend python manage.py test pages`

ชุดทดสอบเดิม: `docker compose exec backend python -m pytest -q`
ชุดนี้เขียนข้อมูลบิลจริงในฐานที่ชี้อยู่ ให้รันเฉพาะฐานเดโม/ฐานทดสอบ

## ขอบเขตการย้ายครั้งนี้

ย้ายจาก FastAPI/Jinja2 ไปเป็น Django Templates จริง แยกเว็บออกจาก API
เพิ่ม gateway, Docker และการตั้งค่า VS Code ไม่ได้เปลี่ยน schema ธุรกิจ
ฟังก์ชันเดิมเรื่องแต้มสะสม วัตถุดิบ การปิดบิล/เคลียร์โต๊ะ และการรับเงิน
ยังต้องปรับตามรายการตรวจระบบก่อนหน้าเป็นงานถัดไป
