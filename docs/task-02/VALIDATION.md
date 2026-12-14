# หลักฐานตรวจทางเทคนิค TASK-02

ตรวจในเครื่องวันที่ 12 ธันวาคม 2026 (Asia/Bangkok), Compose project smartorder-django ไม่มีการ reset ฐานเดิม ไม่มี commit/push หรือแก้สถานะ Issue

| การตรวจ | ผล |
|---|---|
| Export PostgreSQL catalog | 21 tables / 127 columns; PK/FK/check/unique/index/view/trigger ครบตาม metadata |
| เทียบ schema dev | dev 13 tables, local schema 20 + catalog_migrations ใน live DB; บันทึก blob c8292533d5540c8460d69d33b361f79c20941f32 |
| openapi-current.json | ผ่าน openapi-spec-validator; ทุก operation มี security และ x-roles; validation error ประกาศ 400 |
| openapi-target.json | ผ่าน validator; 10 paths planned; ไม่เพิ่ม routes ลง server |
| backend pytest ทั้งชุด | **34 passed**; raw output [backend-tests.txt](backend-tests.txt) |
| Django tests | **8 passed**; raw output [frontend-tests.txt](frontend-tests.txt) |
| docker compose config --quiet | ผ่าน |
| nginx -t | syntax ok / test successful |

## ขอบเขต test ใหม่

`backend/tests/test_task02_contracts.py`:

1. Validate OpenAPI live และตรวจ security/role/error metadata ทุก operation กับ core response schema ทั้ง 5 กลุ่ม
2. Request validation จริงให้ 400 และ error envelope ตรง schema
3. เปิดโต๊ะ → สั่ง → ยกเลิกจาน pending → สั่งใหม่ → claim → ready → served → pay; response JSON จริงผ่าน schema; QR หลังปิดรอบถูกปฏิเสธทั้ง REST และ WS ใหม่
4. ปิดบัญชีพนักงานทดสอบแล้ว JWT เดิมเปิด WS ใหม่ไม่ได้ เช่นเดียวกับ REST

ชุดเดิมครอบคลุมยอดเงิน snapshot, options, ไข่/จำนวน, วัตถุดิบหมด/เปิดใหม่, claim/status, WebSocket broadcast, รายงาน, CRUD, gateway และ QR redirect ไม่ได้แปลว่าทุก permutation ของทุก role/endpoint ถูก integration test หมด งาน #6 ต้องขยาย negative matrix ตาม ENDPOINTS.md

## ข้อค้นพบและการแก้ในรอบนี้

- OpenAPI เดิมมี request models แต่ยังไม่ประกาศ security schemes/roles และ success schema ของ core routes; เพิ่ม contracts.py โดยไม่เพิ่ม API planned เข้า runtime
- Validation handler คืน 400 แต่ OpenAPI auto-generated เคยระบุ 422; ปรับ contract ให้ตรง runtime
- WS handshake เดิมดู role จาก JWT อย่างเดียวและไม่ได้เช็ก closed สำหรับ QR; เปลี่ยนใช้ active user/QR guard เดียวกับ HTTP และเพิ่ม regression test
- แนวทางออกแบบ legacy กับ Figma ใหม่ต่างกันในเงิน/โต๊ะ/แต้ม; ทำ current และ target คนละสัญญา และระบุ migration/handoff แทนการอ้างว่าฟังก์ชันใหม่ทำแล้ว
- เก็บ reference dev แบบ read-only หลัง connector GitHub อ่าน repo นี้ไม่ได้ ใช้ GitHub CLI ที่มี session อยู่เพื่ออ่าน Issue และ schema โดยไม่แก้ remote

## ข้อจำกัดที่ยังคงอยู่

- ผู้ใช้ยืนยันรับสรุปแบบเป้าหมายแล้วตาม USER_ACCEPTANCE.json; ผลทบทวนของสมาชิกผู้รับผิดชอบแต่ละคนยัง pending ใน REVIEW.md
- WS ที่เปิดค้างยังไม่ revalidate role/QR เป็นระยะ; ไม่มี event replay/outbox และใช้ worker เดียว
- printed QR/table-entry lookup เป็น public และเดาเลขโต๊ะได้ การแยก scope ของ token ไม่ได้ยืนยันการอยู่ที่โต๊ะจริง ดู RBAC.md
- คิว current เรียง FIFO แต่ไม่บังคับ claim จานแรก; ลูกค้ายังไม่ได้รับ item.overdue จาก server
- API ปัจจุบันยังมี legacy loyalty และสถานะ low; วัตถุดิบที่ผูกตัวเลือกโปรตีนทำงานแล้ว แต่ required ingredient ทุกสูตรยังเป็น target
- รับบางส่วน/เคลียร์/ย้ายรวมแยกบิลเป็นสเปกเป้าหมาย ยังไม่มี runtime/migration ฟังก์ชันเหล่านี้
- ผล latency ในเครื่องไม่ยืนยัน SLA บนโทรศัพท์หรือร้านจริง ต้องมีการวัดเครือข่ายและโหลดที่ตกลงร่วมกัน

## ตรวจรูปแบบไฟล์ JSON ด้วยมือ

```powershell
Get-Content docs/task-02/openapi-current.json -Raw | docker compose exec -T backend python -c "import json,sys; from openapi_spec_validator import validate; validate(json.load(sys.stdin))"
Get-Content docs/task-02/openapi-target.json -Raw | docker compose exec -T backend python -c "import json,sys; from openapi_spec_validator import validate; validate(json.load(sys.stdin))"
```
