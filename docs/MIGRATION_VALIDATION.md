> บันทึกช่วงย้ายระบบเดิม: เอกสารสถาปัตยกรรมและสถานะล่าสุดอยู่ [ชุด TASK-02](task-02/README.md) หลังบันทึกนี้มีการปรับ UI และเมนูเลือกวัตถุดิบแล้ว ส่วนการรับเงิน/รอเคลียร์และฟังก์ชันที่เหลือแยก current/target ไว้ชัดเจนในชุดล่าสุด

# ผลตรวจการย้ายเป็น Django — 12 ธันวาคม 2026

## สิ่งที่ทำ

- ย้าย templates/static จาก FastAPI ไป `frontend/` และ render ด้วย Django Template Engine
- แปลง owner navigation จาก Jinja expressions เป็น Django forloop
- เพิ่ม Django ASGI, views, URLconf, static collection และข้อผิดพลาดเมื่อ API ติดต่อไม่ได้
- ให้ Django resolve QR โต๊ะผ่าน FastAPI `/api/v1/table-entry/{table_no}`
- เพิ่ม Nginx gateway รวม Django, FastAPI และ WebSocket ไว้ origin เดียว
- แยก service PostgreSQL / backend / frontend / gateway และเพิ่ม health checks
- เพิ่ม VS Code tasks, virtual environment และเอกสารรันระบบ
- ปรับแถวหัวหน้าครัว/ผังโต๊ะให้ wrap บนมือถือ และปุ่มสัมผัสขั้นต่ำ 44px
- ทำงานเฉพาะในเครื่อง ไม่มี commit/push หรือแก้ Issue ใน GitHub

## ผลทดสอบจริง

| การตรวจ | ผล |
|---|---|
| `docker compose config --quiet` | ผ่าน |
| `nginx -t` | ผ่าน |
| Django `manage.py check` | ไม่มีปัญหา |
| Django `manage.py test pages` | 8 ผ่าน |
| API เดิม `pytest` ก่อนเพิ่ม gateway tests | 20 ผ่าน รวม WebSocket/full order lifecycle |
| `pytest tests/test_gateway.py` | 7 ผ่าน |
| หน้า login/front/kitchen/owner/order ผ่าน gateway | HTTP 200 ทั้งหมด |
| Django/API health แยก service | HTTP 200 ทั้งคู่ |
| CSS/JavaScript/ฟอนต์ไอคอนผ่าน static gateway | HTTP 200 |
| QR โต๊ะ Django → API → หน้าลูกค้า | ผ่าน; host/port ของ gateway ไม่หาย |
| เบราว์เซอร์จริง | ล็อกอินเจ้าของร้าน/ครัว/หน้าร้านสำเร็จ; WebSocket แสดงเรียลไทม์ |
| ครัว 320px หลังแก้ | scrollWidth 305px ≤ viewport 320px |
| เจ้าของร้าน/ครัว 390px | scrollWidth 375px ≤ viewport 390px |

ใช้ Compose project `smartorder-django` และ PostgreSQL volume ใหม่สำหรับเดโมนี้
โหลดข้อมูลตัวอย่าง 28 วันในฐานใหม่นี้ ไม่ได้รีเซ็ตฐานข้อมูลภายนอก

## สิ่งที่ยังเป็นพฤติกรรมเดิม

การย้ายครั้งนี้เปลี่ยนสถาปัตยกรรมตามคำขอ ไม่ได้แก้ฟังก์ชันธุรกิจทั้งหมด
ยังมีแต้มสะสม เมนูแยกเนื้อสัตว์ สถานะวัตถุดิบสามระดับ และการคืนโต๊ะทันทีหลังปิดบิล
ยังต้องทำโฟลว์รอตรวจรับเงิน/รอเคลียร์ การยกเลิกโดยแม่ครัว
การเชื่อมตัวเลือกวัตถุดิบกับของหมด และย้าย/รวม/แยกบิล/รับเงินบางส่วนตามแบบล่าสุด
หน้าตาเป็น Responsive ของเดโมเดิมที่ย้ายมา Django ยังไม่ได้แทนทุกหน้าด้วย Figma
