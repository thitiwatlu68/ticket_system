# System Architecture — Smart Order / ร้านครัวนนท์

วันที่จัดทำ 12 ธันวาคม 2026 (Asia/Bangkok) • ขอบเขต TASK-02 / Issue #3

## เทคโนโลยีและเส้นทางข้อมูล

![สถาปัตยกรรมระบบปัจจุบัน](architecture-current.svg)

ระบบเป็น Responsive Web Application ภาษา Python ใช้ Django Templates สำหรับหน้าเว็บ, JavaScript สำหรับ interaction, FastAPI สำหรับ REST API และ WebSocket, PostgreSQL 16 สำหรับข้อมูลธุรกิจ และ Nginx เป็น gateway ที่ origin เดียวกัน ไม่มีฐาน SQLite หรือบัญชีผู้ใช้ Django แยกอีกชุด

```mermaid
flowchart LR
  C[ลูกค้า: เมนู เลือกวัตถุดิบ ตะกร้า รายการ บิล] --> G[Nginx gateway :8000]
  F[หน้าร้าน: โต๊ะ ออเดอร์ เสิร์ฟ ตรวจรับเงิน] --> G
  K[ครัว: คิว รับงาน เสร็จรายจาน เปิด/ปิดวัตถุดิบ] --> G
  O[เจ้าของ: บัญชี เมนู วัตถุดิบ ค่าใช้จ่าย รายงาน] --> G
  G -->|GET หน้าเว็บ| D[Django ASGI / Templates]
  G -->|/static| S[CSS SVG ฟอนต์ รูปภาพในเครื่อง]
  G -->|/api/v1| A[FastAPI / RBAC / Business transactions]
  G <-->|/ws| W[WebSocket hub: FastAPI worker เดียว]
  D -->|GET รอบโต๊ะผ่าน API ภายใน| A
  A --> P[(PostgreSQL 16)]
  A -->|หลัง commit| W
```

| Module | Source | Responsibility |
|---|---|---|
| Web shell / QR redirect | `frontend/pages/views.py`, `frontend/config/urls.py` | render 5 entry pages, resolve `/t/T02` เป็น QR รอบปัจจุบัน, แสดง 503 เมื่อ API ติดต่อไม่ได้ |
| Customer UI | `frontend/templates/order.html` | ยินดีต้อนรับ → เมนู → เลือกวัตถุดิบ → ตะกร้า → รายการ → บิล |
| Front / Kitchen / Owner UI | templates ชื่อ `front`, `kitchen`, `owner` | แยกหน้าและ navigation ตามบทบาท ใช้ข้อมูล API จริง |
| Shared interaction | `frontend/static/app.js`, `ui.js`, `figma.css` | ราคาในตะกร้า, modal, SVG icons, responsive และ WebSocket refresh |
| Authentication / RBAC | `backend/app/auth.py` | bcrypt, JWT, อ่านบทบาทและสถานะบัญชีล่าสุดจาก DB, QR scope รายรอบ |
| Domain service | `backend/app/services.py` | transaction เปิดรอบ สั่งอาหาร สถานะ ยกเลิก รับเงิน/ใบเสร็จ |
| Public / Staff / Admin / Reports | `backend/app/routers/` | request validation และการเข้าถึงข้อมูลตามบทบาท |
| Data / constraints | `db/schema.sql`, `backend/migrate_menu_selection.py` | PK/FK, unique, checks, transition trigger, views ยอดรวม และ upgrade catalog |
| API contract | `backend/app/contracts.py` | OpenAPI จาก routes จริง พร้อม security/roles/error/core response schemas |

## สถานะที่ทำงานในโค้ดปัจจุบัน

1. หน้าร้านเปิดโต๊ะ สร้าง `table_sessions` และ QR token ใหม่ต่อรอบ พิมพ์ QR โต๊ะแบบคงที่ก็ได้แต่จะ resolve เข้ารอบปัจจุบัน
2. ลูกค้าเลือกเมนูกลาง เช่น กะเพรา แล้วเลือกวัตถุดิบหลายชนิด ต้องมีอย่างน้อยหนึ่งตัวเลือกในกลุ่มบังคับ พร้อมความเผ็ด จำนวน และหมายเหตุ
3. FastAPI ตรวจราคา/ของหมด/สิทธิ์อีกครั้ง บันทึกทั้งออเดอร์ใน transaction เดียว ชื่อและราคาเป็น snapshot จึงไม่เปลี่ยนบิลเก่าเมื่อแก้ catalog
4. สถานะอยู่รายจาน: `pending → cooking → ready → served`; ยกเลิกเฉพาะ `pending`; claim ใช้ row lock + DB trigger ป้องกันการรับซ้ำ
5. คิวเรียง `(created_at, id)`; API ยังอนุญาตครัวเลือกรับจานใดก็ได้ จึงยังไม่ใช่ FIFO แบบบังคับ
6. คิวใช้เวลาเริ่มจากส่งรายการ (`order_items.created_at`) ค่าเริ่มต้น 20 นาที; background task ตรวจทุก 15 วินาที เหตุการณ์อาจช้ากว่าเกณฑ์ถึงหนึ่งรอบตรวจ
7. รับเงินเป็นหน้าที่พนักงาน `/sessions/{id}/pay`; เงินสดหรือ QR เป็นการยืนยันด้วยคน ไม่มี bank API/webhook หรือการตรวจสลิปอัตโนมัติ
8. เดโมปัจจุบันรับเต็มยอด ปิดบิล และคืนโต๊ะทันที ยังไม่มีสถานะรอเคลียร์/รับเงินบางส่วน/ย้ายรวมแยกบิลจริง

## แบบเป้าหมายที่ยืนยันจากการสนทนา

รายละเอียดโครงสร้างและ endpoints ใหม่อยู่ [TARGET_DESIGN.md](TARGET_DESIGN.md) และ `openapi-target.json` (แบบออกแบบ ยังไม่ได้ติดตั้งใน runtime)

```mermaid
sequenceDiagram
  actor F as พนักงาน
  actor C as ลูกค้า
  participant A as FastAPI
  participant P as PostgreSQL
  actor K as ครัว
  F->>A: เปิดโต๊ะ / รอบใหม่
  A->>P: บันทึกรอบ + token
  C->>A: สแกน QR / เลือกเมนูและวัตถุดิบ / ส่ง
  A->>P: บันทึกออเดอร์ + snapshot
  A-->>K: order.created หลัง commit
  K->>A: รับทำและทำเสร็จแยกรายการ
  A-->>F: รายการพร้อมเสิร์ฟ
  F->>A: ยืนยันเสิร์ฟ
  C->>A: เรียกบิล / แจ้งจ่าย QR หรือเงินสด
  A-->>C: อยู่หน้าบิล: รอพนักงานตรวจ
  A-->>F: แจ้งตรวจรับเงินในหน้าพนักงาน
  F->>A: ยืนยันรับเงินจำนวนจริง
  A->>P: payment + ยอดคงเหลือ
  A-->>C: หากครบและปิดบิล: ชำระเรียบร้อย
  A-->>F: โต๊ะรอเคลียร์
  F->>A: กดเคลียร์โต๊ะ
  A->>P: รอบสิ้นสุด / QR เก่าใช้ไม่ได้ / โต๊ะว่าง
```

ลูกค้าไม่ถูก navigate ไปหน้าพนักงาน สถานะเปลี่ยนด้วย event แล้วดึง API ของลูกค้าอีกครั้ง โต๊ะ 02 และ 03 ใช้ component และกฎเดียวกัน ต่างเพียงข้อมูล กรณีตัวอย่าง 02 กะเพรา 90 บาท / 03 กะเพรา 90 + ผัดคะน้า 75 = 165 บาท ยอดขายที่รับครบสองบิล = 255 บาท

## ธุรกรรมและการกู้การเชื่อมต่อ

- PostgreSQL เป็นแหล่งข้อมูลจริง; frontend ไม่รับยอดจาก client เป็นยอดชำระ
- เปิดโต๊ะชนกันใช้ unique partial index; claim/cancel ใช้ row lock และ transition trigger; pay lock รอบบิลและ unique payment ป้องกันปิดซ้ำ
- event ส่งหลัง commit ไม่มี durable outbox หรือ replay ในปัจจุบัน ถ้า event หลุดให้ fetch REST ใหม่เมื่อ reconnect
- WS hub อยู่ใน RAM ใช้ backend 1 worker เท่านั้น การเพิ่ม workers/replicas ต้องมี broker/pubsub และออกแบบ event ordering ก่อน
- เป้าหมายการอัปเดตภายใน 1–3 วินาทีต้องวัดบนเครือข่ายจริง; unit/integration test ในเครื่องไม่ใช่หลักฐานประสิทธิภาพ production

## Deployment / Operational boundaries

- `docker compose up -d --build`: PostgreSQL → FastAPI → Django → gateway ตาม health check; static เสิร์ฟจาก volume ที่ collectstatic สร้าง
- DB และ backend ไม่เปิดพอร์ตออก host; gateway เปิด 8000; Adminer เป็น profile tools ผูก loopback เท่านั้น
- `.env` เก็บ secret ในเครื่องและไม่ส่งออกเป็นชิ้นงาน; ไฟล์ JSON ในชุดนี้มี schema/catalog metadata ไม่บันทึกข้อมูลลูกค้าหรือ token จริง
- เครื่องทดลองใช้ HTTP localhost; ก่อนใช้งานร้านจริงต้องตั้ง HTTPS/WSS, trusted host, public QR URL, backup และทดสอบ restore
- JWT ใน localStorage ของเดโมมีความเสี่ยงเมื่อมี XSS; หลีกเลี่ยง inline HTML ที่ไม่ escape และวางแผน CSP/cookie strategy ก่อน production
- เวลาในฐานเป็น TIMESTAMPTZ, สรุปรายวัน Asia/Bangkok; เงินใน DB เป็น NUMERIC(10,2), API v1 แสดง JSON number เป้าหมายการรับเงินจริงใช้จำนวนสตางค์ในคำขอใหม่
- ไม่มีระบบหักสต็อกจำนวน/ต้นทุนต่อสูตร, ไม่มีแต้มสะสมในแบบเป้าหมาย และไม่เชื่อมธนาคาร

## Decisions / เหตุผล

| Decision | เหตุผลและผลที่ต้องรับผิดชอบ |
|---|---|
| Django render / FastAPI owns business data | ตรง stack ที่ผู้ใช้เลือก ลดการมี business rule/ORM ซ้ำสองชุด |
| Same-origin gateway | ลด CORS configuration และให้ URL บนมือถือ/QR ชี้ปลายทางเดียว |
| item-level state | สองเมนูในออเดอร์เดียวทำเสร็จ/รอนานต่างกันได้ |
| Snapshot price/labels | เก็บสิ่งที่ลูกค้าตกลง ณ เวลาสั่ง ไม่อิงราคาปัจจุบันในประวัติ |
| Manual cashier confirmation | QR แสดงช่องทางรับเงิน ไม่ใช่หลักฐานว่าเงินเข้า ต้องตรวจบัญชีร้าน/เงินสดจริง |
| Separate physical session and financial bill (target) | รองรับแยก/รวมบิล รับเงินบางส่วน และรอเคลียร์โดยไม่สับสนสถานะ |
