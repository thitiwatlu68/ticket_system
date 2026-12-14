# WebSocket contract — Current

Endpoint: `/ws?channel=<channel>&token=<credential>` ผ่าน gateway เดียวกับหน้าเว็บ ใช้ `wss` เมื่อเป็น HTTPS

## Channel / lifecycle

| channel | Credential | Subscriber |
|---|---|---|
| `front` | Staff JWT | พนักงานสามบทบาท |
| `kitchen` | Staff JWT | พนักงานสามบทบาท |
| `session:<integer>` | QR token ที่ตรง id และรอบยังไม่ปิด | ลูกค้าในรอบนั้น |

Handshake ปฏิเสธด้วย 4401 เมื่อไม่ผ่านสิทธิ์ Client ส่งข้อความ `ping` ทุก 25 วินาทีเพื่อไม่ให้ gateway timeout; server รับแต่ไม่ตอบ pong และไม่ตีความเป็นคำสั่งธุรกิจ คำสั่งทั้งหมดใช้ REST

รูปแบบทุก event:

```json
{"event":"item.status_changed","data":{"order_item_id":101,"session_id":20,"status":"ready","by":"kitchen1","at":"2026-12-12T10:00:00+00:00"}}
```

`at` เป็นเวลาส่ง UTC ISO 8601; จอแปลงเป็น Asia/Bangkok ไม่มี `event_id`, sequence, replay cursor หรือ acknowledgement ในรุ่นปัจจุบัน

## รายการเหตุการณ์จาก source code

| Event | Payload data นอกเหนือจาก at | Destination | Trigger |
|---|---|---|---|
| `session.opened` | id, status, opened_at; table_no เฉพาะ dine_in | front | transaction เปิดโต๊ะ/กลับบ้าน commit |
| `order.created` | order_id, session_id, table_no, type, items[{order_item_id,item_name,quantity}] | front, kitchen, session:id | transaction สั่งอาหาร commit |
| `item.status_changed` | order_item_id, session_id, status, by | front, kitchen, session:id | claim/ready/served/cancel/owner override commit |
| `bill.requested` | session_id, table_no, type, total_amount | front, kitchen, session:id | ลูกค้าเรียกบิล; คำขอซ้ำอาจส่งซ้ำได้ |
| `session.closed` | session_id | front, kitchen, session:id | รับเงินเต็มยอดหรือปิดบิลเปล่า |
| `menu.availability_changed` | menu_item_id, name; availability,by เฉพาะ route เปิด/ปิด | ทุก channel ที่เชื่อมอยู่ | แก้ catalog/เปิดปิดเมนู; ให้ fetch menu ใหม่ ไม่สมมติว่ามี availability ทุกครั้ง |
| `ingredient.status_changed` | id,status; name,by เฉพาะ route status | ทุก channel ที่เชื่อมอยู่ | ครัว/เจ้าของแก้สถานะ/แก้วัตถุดิบ; ให้ fetch menu + ingredients ใหม่ |
| `item.overdue` | order_item_id,item_name,table_no,type,waiting_minutes | front,kitchen | task ตรวจทุก 15 วินาที พบรายการ pending/cooking ถึงเกณฑ์ 20 นาที |
| `demo.reset` | ไม่มีฟิลด์ธุรกิจ | ทุก channel | reset demo เสร็จ |

เหตุการณ์ `reconnected` ใน frontend เป็น event สังเคราะห์จาก `connectWS` ไม่ได้ส่งจาก server

ข้อจำกัดที่ต้องรู้: `item.overdue` server ปัจจุบันยังไม่ส่งเข้าช่องลูกค้า และ payload ไม่มี session_id; ห้ามระบุว่าลูกค้าได้รับข้อความรอนานจริงจนกว่าจะเพิ่มในงานฟังก์ชัน การกะพริบในจอควรระบุข้อความและเคารพ prefers-reduced-motion กะพริบเฉพาะรายการที่ถึงเกณฑ์

## Reconnect / consistency

1. ต่อ WS ไม่ผ่าน → แสดงกำลังเชื่อมใหม่ → retry ทุก 2 วินาทีตาม client ปัจจุบัน
2. เมื่อ reconnect → fetch snapshot REST ก่อนแสดง state ล่าสุด ไม่ใช้เวลาจาก browser เป็นเวลารับออเดอร์ใหม่
3. handler ต้อง idempotent: event ซ้ำให้ reload/replace snapshot ไม่ append จานซ้ำ
4. mutation commit ก่อน emit; ถ้า WS ส่งไม่สำเร็จ ข้อมูล DB ยังคงถูกบันทึก ไม่มี rollback ย้อนตาม WS
5. การส่งข้าม thread ผ่าน run_coroutine_threadsafe ไม่รับประกันลำดับรวมระหว่าง transactions; REST เป็นตัวตัดสิน
6. Hub ใช้หน่วยความจำและไม่มี durable outbox เมื่อ process restart event อาจสูญหาย ห้ามรันหลาย workers โดยยังไม่มี broker

## แบบเป้าหมายสำหรับรุ่นถัดไป

ยังไม่อยู่ใน runtime: `payment.notice_created` → เฉพาะหน้าร้าน, `payment.confirmed`/`bill.updated` → หน้าร้านและ customer sessions ที่เกี่ยวข้อง, `table.awaiting_clear`/`table.cleared` → หน้าร้าน, `item.overdue` ที่เพิ่ม session_id → ลูกค้ารอบนั้น, `session.moved`, `bill.merged`, `bill.split` → เฉพาะผู้เกี่ยวข้อง

Envelope เป้าหมายเพิ่ม event_id, aggregate_type/id/version, occurred_at และ outbox record หลัง commit เพื่อ deduplicate/replay โดยไม่ส่ง credentials/proof/payment account ไปทั้งร้าน รายละเอียด payload อยู่ใน [TARGET_DESIGN.md](TARGET_DESIGN.md)
