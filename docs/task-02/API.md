# REST API Contract

## ไฟล์ที่ใช้พัฒนา

- `openapi-current.json`: OpenAPI 3.1 จาก routes ปัจจุบัน ใช้กับ Swagger Editor/Postman ที่รองรับ OpenAPI; runtime เปิดที่ `/docs` และ `/openapi.json`
- `ENDPOINTS.md`: endpoint ทั้งหมดพร้อม role จาก dependency จริง
- `openapi-target.json`: งานออกแบบ endpoint รุ่นถัดไป มี `x-implementation: planned` และยังเรียกไม่ได้ในเว็บปัจจุบัน
- `backend/export_contract.py openapi`: สร้าง contract ปัจจุบันซ้ำจาก source

Base URL เครื่องพัฒนา `http://localhost:8000`; prefix `/api/v1` ที่ runtime; `/api/v2` ในแบบเป้าหมายใช้ระบุสัญญาที่เปลี่ยนพฤติกรรม ไม่ได้ประกาศว่าเปิดใช้งานแล้ว

## Authentication

1. `POST /api/v1/auth/login` body `{"username":"front1","password":"<password>"}` → 200 `{"access_token":"<JWT>","role":"front_staff","full_name":"พนักงานหน้าร้าน 1"}`
2. หน้าร้าน/ครัว/เจ้าของส่ง `Authorization: Bearer <JWT>`; Swagger เลือก Authorize → StaffJWT
3. ลูกค้าส่ง `X-Session-Token: <QR token>`; Swagger Authorize → CustomerSession
4. `/orders` และ `/order-items/{id}/cancel` ใช้ได้ทั้งสองแบบ โดย QR มีลำดับตรวจเหนือ JWT หากส่งมาพร้อมกัน หลีกเลี่ยงการส่งสอง credential ในคำขอเดียว
5. หน้า Django เป็น UI shell; ต้องตรวจสิทธิ์ที่ API เสมอ QR ไม่ใช่สิทธิ์เข้าจอพนักงาน

HTTP ใช้ JSON UTF-8; เงินรุ่น v1 เป็น JSON number หน่วยบาท (DB NUMERIC), เวลาเป็น ISO 8601; table_no เช่น T02; ID เป็น integer ตัวอย่างด้านล่างเป็นค่าประกอบคำอธิบาย ไม่ใช่ ID ที่รับประกันในฐานผู้ใช้

## 1. เปิดโต๊ะ

`POST /api/v1/tables/{table_id}/sessions` • หน้าร้านเท่านั้น • ไม่มี request body

201:

```json
{"id":20,"status":"open","opened_at":"2026-12-12T12:10:00+07:00","table_no":"T02"}
```

จากนั้น `GET /api/v1/sessions/20/link` → `{"url":"http://localhost:8000/order?t=<token>","qr_svg":"<svg>...</svg>"}`; printed QR ใช้ `/tables/{table_id}/link` → `/t/T02`

ปฏิเสธ 401 UNAUTHORIZED / 403 FORBIDDEN / 404 NOT_FOUND / 409 TABLE_BUSY; unique partial index ป้องกันเปิดรอบพร้อมกันสองคำขอ

## 2. เลือกเมนูและส่งออเดอร์

`GET /api/v1/menu` → categories/items/option_groups/options แต่ละตัวเลือกมี `available` หาก false ห้ามเลือก กลุ่ม `is_required` ต้องเลือกอย่างน้อยหนึ่งอย่างและไม่เกิน `max_select` ห้าม hardcode option ID เพราะเปลี่ยนหลัง reset/เพิ่มเมนู

ตัวอย่างคำขอ `POST /api/v1/orders` จากลูกค้า:

```json
{"items":[{"menu_item_id":29,"quantity":1,"option_ids":[141,142,149],"note":"ไม่ใส่ผัก"}],"note":"ขอช้อนเพิ่ม"}
```

141/142/149 เป็นตัวอย่างหมูสับ/หมูกรอบ/เผ็ดกลาง ต้องเลือก ID จาก `/menu` จริง พนักงานสั่งแทนเพิ่ม `session_id` ใน body; ลูกค้าไม่สามารถเปลี่ยนโต๊ะด้วย session_id ที่ส่งมา

201:

```json
{"order_id":81,"session_id":20,"table_no":"T02","type":"dine_in","items":[{"order_item_id":101,"item_name":"กะเพรา","quantity":1}]}
```

ราคาเชื่อถือได้อ่านจาก `GET /sessions/current` หรือ `/sessions/{id}`: กะเพราฐาน 45 + หมูกรอบ 30 + หมูสับ 15 = 90 บาท ไม่รับราคา client ไปคำนวณเงินจริง; `items[].options` เก็บ name/extra_price snapshot

ปฏิเสธ 400 VALIDATION_ERROR/BAD_OPTION/OPTION_REQUIRED, 409 SOLD_OUT/SESSION_CLOSED/BILL_REQUESTED, 401/403 ตาม credential; atomic ทั้งออเดอร์ ไม่มีจานแรกถูกสร้างค้างถ้าจานถัดไปไม่ผ่าน

## 3. ครัวรับงานและทำเสร็จรายจาน

`POST /api/v1/order-items/101/claim` • kitchen • ไม่มี body → 200:

```json
{"order_item_id":101,"session_id":20,"status":"cooking","by":"kitchen1"}
```

`PATCH /api/v1/order-items/101/status` body `{"status":"ready"}` • kitchen/owner → payload เดิม status ready

`PATCH /api/v1/order-items/101/status` body `{"status":"served"}` • front_staff/owner → status served

รับซ้ำ/ข้ามขั้น 409 INVALID_TRANSITION; ผิดบทบาท 403 FORBIDDEN; status อื่น 400 VALIDATION_ERROR; ไม่พบจาน 404 NOT_FOUND สองจานในออเดอร์เดียวกันทำเสร็จทีละจานได้

## 4. ยกเลิกเมื่อรอทำ

`POST /api/v1/order-items/101/cancel` • customer own / front_staff / owner

```json
{"reason":"วัตถุดิบหมด"}
```

200 payload `ItemStatusResponse` status cancelled; คำขอลูกค้า `{}` ใช้เหตุผลตั้งต้นลูกค้ายกเลิกเอง พนักงานต้องให้เหตุผลอย่างน้อย 2 ตัวอักษร ครัวยังไม่อนุญาตใน runtime แต่แบบเป้าหมายเพิ่มสิทธิ์เฉพาะ pending

409 NOT_CANCELLABLE เมื่อ cooking/ready/served/cancelled, 400 REASON_REQUIRED, 404 NOT_FOUND เมื่อ QR คนละรอบ ไม่เปิดเผยรายการโต๊ะอื่น

## 5. เรียกบิลและยืนยันรับเงิน

ลูกค้า `POST /api/v1/sessions/current/request-bill` ไม่มี body → 200 `{"session_id":20,"status":"bill_requested","total_amount":90}`

หน้าร้าน `POST /api/v1/sessions/20/pay`:

```json
{"method":"qr"}
```

200:

```json
{"receipt_no":"R20261212-0001","total_amount":90,"issued_at":"2026-12-12T12:40:00+07:00","method":"qr","paid_at":"2026-12-12T12:40:00+07:00","cashier":"พนักงานหน้าร้าน 1","table_no":"T02","type":"dine_in","session_id":20,"items":[{"item_name":"กะเพรา","quantity":1,"unit_price":45,"line_total":90,"options":"หมูสับ, หมูกรอบ, เผ็ดกลาง"}],"shop_name":"ร้านครัวนนท์","points_earned":0}
```

`points_earned` เป็น legacy ของเดโม ไม่ใช่ฟังก์ชันที่ต้องนำไปออกแบบต่อ รุ่นปัจจุบันรับเต็มยอด, ออกใบเสร็จ, ปิดรอบ และคืนโต๊ะใน transaction เดียว หากมี ready จะถูกเปลี่ยน served อัตโนมัติโดย service; แบบเป้าหมายยกเลิกพฤติกรรมอัตโนมัตินี้และใช้รอเคลียร์

409 ITEMS_IN_PROGRESS / ALREADY_PAID / EMPTY_BILL; method นอก cash/qr → 400 VALIDATION_ERROR; ลูกค้าใช้ QR เรียก pay ไม่ได้ 401; ครัว/เจ้าของใช้ JWT ได้ 403

ไม่มีการตรวจธนาคารใน API นี้ พนักงานต้องตรวจยอดเข้าในบัญชีร้านหรือเงินสดจริงก่อนกด pay ลูกค้าแสดงสลิปหรือกดแจ้งจ่ายไม่ได้เป็นการยืนยันยอดของระบบ

## Error envelope

```json
{"detail":"เลือกวัตถุดิบก่อนส่งออเดอร์","code":"OPTION_REQUIRED"}
```

400 = รูปแบบ/ข้อมูลธุรกิจผิด, 401 = credential ไม่ผ่าน, 403 = บทบาทถูกปฏิเสธ, 404 = ไม่พบหรืออยู่นอก scope, 409 = สถานะชนกัน, 500 = ข้อผิดพลาดภายใน Pydantic validation ถูกแปลงเป็น 400 โดย main.py จึงไม่ประกาศ 422 ใน contract ปัจจุบัน

## Idempotency และข้อจำกัด

- v1 ยังไม่มี Idempotency-Key สำหรับ `/orders`; UI disable ระหว่างส่งช่วยลดกดซ้ำแต่ไม่รับประกัน exactly once หากเครือข่ายขาดหลัง commit ต้องตรวจรายการก่อนลองส่งใหม่
- pay ซ้ำถูกปฏิเสธ 409 ด้วย lock/unique ไม่ใช่ replay response
- แบบเป้าหมาย payment confirmation ใช้ Idempotency-Key และจำนวนสตางค์ พร้อม lock ยอดคงเหลือ; ห้ามนำ contract planned ไปเขียน client แล้วคาดว่าจะเรียก runtime ได้
