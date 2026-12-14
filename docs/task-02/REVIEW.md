# ผลตรวจและแบบบันทึกทบทวนร่วมกัน

Issue #3 ระบุ “แนบลิงก์ชิ้นงานและผลทบทวนร่วมกันก่อนส่งต่อ #5 และ #6” ไฟล์นี้จัดเตรียมหลักฐานทางเทคนิคและหัวข้อทบทวนไว้แล้ว ผู้ใช้ยืนยันรับสรุปแบบเป้าหมายแล้ว ส่วนสมาชิกผู้รับผิดชอบยังรอทบทวน ห้ามเปลี่ยน pending เป็นผ่านจาก test อัตโนมัติหรือใส่ชื่อผู้ตรวจแทนบุคคลนั้น

## สถานะผู้ทบทวน

| ผู้ทบทวน | ขอบเขต | สถานะ | วันที่/หลักฐาน |
|---|---|---|---|
| ผู้ช่วย Codex | เทียบ source/catalog/dev, contract validation, integration tests | ตรวจทางเทคนิคแล้ว | 12 ธันวาคม 2026; VALIDATION.md + test outputs |
| ฐิติวัฒน์ (ผู้รับผิดชอบตาม Issue) | Architecture/UI contract/QR & WS | รอทบทวน | ยังไม่มี |
| เบญจมาศ (ผู้รับผิดชอบตาม Issue) | ERD/3NF/RBAC/API และแผน migration | รอทบทวน | ยังไม่มี |
| ผู้ใช้ในบทสนทนานี้ (ไม่ได้ระบุชื่อ) | สรุป business flow เป้าหมายตามคำถามยืนยัน | ยืนยันรับแบบเป้าหมายแล้ว | 12 ธันวาคม 2026; คำตอบตรง “ยืนยันรับแบบเป้าหมายตามนี้”; USER_ACCEPTANCE.json |

## ผลยืนยันแบบเป้าหมายจากผู้ใช้

วันที่ 12 ธันวาคม 2026 (Asia/Bangkok) ผู้ใช้ตอบคำถามยืนยันสรุปโฟลว์ด้วยข้อความ:

> ยืนยันรับแบบเป้าหมายตามนี้

ขอบเขตที่ยืนยัน: ลูกค้าเลือกหลายวัตถุดิบ → ครัวทำแยกรายจาน → ลูกค้าแจ้งชำระและรอตรวจในหน้าบิล → พนักงานยืนยันเงินจริง → ปิดบิล → รอเคลียร์ → พนักงานเคลียร์โต๊ะ รวมการย้าย/รวม/แยกบิลและรับเงินบางส่วน โดยไม่มีแต้มสะสมหรือสต็อกจำนวน

เก็บหลักฐานและ SHA-256 ของ TARGET_DESIGN.md / openapi-target.json ที่ได้รับการยืนยันใน [USER_ACCEPTANCE.json](USER_ACCEPTANCE.json) เป็นผลรับสรุปแบบธุรกิจจากผู้ใช้ ไม่ใช่หลักฐานว่าฐิติวัฒน์หรือเบญจมาศได้ตรวจ ERD/RBAC/API ครบแล้ว และไม่เพิ่มการอนุญาตอัป GitHub

## Checklist สำหรับทบทวนในทีม

- [ ] ยืนยัน Django render / FastAPI business/API/WS / PostgreSQL และหน้าจอ 4 บทบาท
- [ ] เปิด ERD และ dictionary แล้วตรวจ PK/FK รอบ→ออเดอร์→จาน→ตัวเลือก snapshot
- [ ] ยืนยันเป้าหมายไม่มีแต้ม ไม่มีจำนวน stock; วัตถุดิบใช้เปิด/ปิด และ fixed menu ต้องมี required ingredient links
- [ ] ยืนยัน rights ตาม RBAC รวมกรณีเจ้าของยังไม่ใช่ cashier โดยอัตโนมัติ และครัวยกเลิก pending ใน target
- [ ] ยืนยันลูกค้าอยู่หน้าบิลรอตรวจ พนักงานตรวจเงินจริงจากหน้าของตน ไม่เชื่อมธนาคาร
- [ ] ยืนยันปิดบิล→รอเคลียร์→กดเคลียร์→โต๊ะว่าง และ QR ช่วงรอเคลียร์อ่านได้อย่างเดียว
- [ ] ยืนยันรูปแบบ bill/allocations/partial payment และการปฏิเสธ merge/split เมื่อมีเงินยืนยันแล้ว
- [ ] ยืนยัน timer จากส่งรายจาน เกิน 20 นาที และนิยามจำนวนออเดอร์เทียบจำนวนจานในรายงาน
- [ ] แยก current กับ planned endpoints ชัดเจน และรับข้อจำกัด WS/retry/FIFO ที่เปิดเผยไว้
- [ ] ใส่ชื่อผู้ทบทวน วันที่ ผล/ข้อแก้ไข และลิงก์หลักฐานจริง ก่อนเปลี่ยน Issue เป็น Done

## ส่งต่องาน #5 และ #6

| งาน | รับชิ้นงาน | สิ่งที่ต้องทำต่อ |
|---|---|---|
| [#5 TASK-03 Docker/ข้อมูลทดสอบ](https://github.com/smartorderproject/smart_order/issues/5) | ARCHITECTURE, DEV_COMPARISON, dictionary, current contract, menu migration | ทดสอบจากเครื่องใหม่; แยก migrate/seed/reset; seed ที่สั่งซ้ำต้องไม่ซ้ำ; backup/restore rehearsal; .env.example ห้ามมี secret; ไม่ใช้ reset เพื่อ upgrade ข้อมูลจริง |
| [#6 AUTH/RBAC](https://github.com/smartorderproject/smart_order/issues/6) | RBAC, ENDPOINTS, OpenAPI current, WS contract, tests ใหม่ | negative tests ทุก endpoint/role, account deactivate/role change, ข้ามโต๊ะ, JWT/QR expiry; เพิ่ม revocation ของ WS ที่เปิดค้าง; จำกัด public table lookup/ใช้ printed QR แบบสุ่ม; ไม่ส่ง password_hash/secret |
| งานฟังก์ชันรุ่นถัดไป | TARGET_DESIGN / openapi-target | เพิ่ม bills/allocations/payment notices/partial/clear/move/merge/split และ UI แยกบทบาท; ไม่ถือว่างานนี้พัฒนา runtime ให้แล้ว |

## แบบบันทึกการทบทวนของสมาชิกทีมที่ยังรออยู่

วันที่/เวลา: รอกรอก

ผู้เข้าร่วม: รอกรอก

ชิ้นงาน version/hash ที่ตรวจ: `manifest.json` ของรอบนี้

ผล: รอกรอก (รับแบบ / รับแบบพร้อมแก้ / ต้องทบทวนใหม่)

ข้อสังเกต/การแก้ไข: รอกรอก

ลิงก์การยืนยัน/บันทึกประชุม: รอกรอก

ไฟล์ชุดนี้ยังอยู่ในเครื่องตามคำสั่งไม่อัป GitHub ดังนั้น checklist ข้อแนบลิงก์/ผลทบทวนใน Issue ยังไม่ถูกทำเครื่องหมายผ่าน
