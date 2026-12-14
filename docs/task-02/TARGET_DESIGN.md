# แบบเป้าหมายตาม Figma / กติกาที่ผู้ใช้ยืนยัน

เอกสารนี้เป็นงานออกแบบของ TASK-02 สำหรับส่งต่องานฟังก์ชัน ไม่ใช่คำอธิบายว่า runtime มีทั้งหมดแล้ว ดู [API.md](API.md) และ [DEV_COMPARISON.md](DEV_COMPARISON.md) เพื่อแยกจากระบบปัจจุบัน

## กฎที่ต้องรักษา

1. พนักงานเปิดโต๊ะก่อนลูกค้าสแกน QR; เมนูเป็นชื่ออาหาร แล้วเลือกวัตถุดิบหลายชนิดพร้อมราคาเพิ่ม; รายการสูตรตายตัวคงชื่อเฉพาะได้
2. ส่งครั้งเดียวอาจมีหลายจาน ครัวรับ/เสร็จทีละจาน สถานะและเวลารออยู่ที่ item; เริ่มนับเมื่อส่ง ไม่เริ่มใหม่เมื่อ claim
3. เกิน 20 นาทีเตือนเฉพาะจานนั้น และส่งข้อความลูกค้า เช่น “รายการนี้ใช้เวลาเตรียมนานกว่าปกติ ครัวกำลังดูแลให้ ขอบคุณที่รอสักครู่ค่ะ” ไม่สร้างออเดอร์ใหม่จากการแจ้งเตือน
4. ลูกค้าและครัวยกเลิกได้เฉพาะ pending พร้อมเหตุผล ครัวเลือกเหตุผลวัตถุดิบหมดได้; เงินที่ยืนยันแล้วไม่ถูกแก้ย้อนโดยยกเลิก ต้องปฏิเสธและให้ทำขั้นตอนแก้ไขที่ตรวจสอบได้
5. วัตถุดิบมีพร้อมขาย/หมด ไม่มีจำนวนสต็อกหรือแต้มสะสม; ของหมดทำให้ตัวเลือกนั้น disabled เมนูที่ต้องใช้วัตถุดิบนั้นทุกสูตรขึ้นหมดทั้งเมนู
6. ลูกค้าสแกนจ่ายหรือจ่ายสด แล้วแจ้ง/นำหลักฐานให้พนักงานตรวจ ลูกค้าอยู่หน้าบิลรอตรวจ พนักงานยืนยันจากหน้าของตนเอง จึงเกิด confirmed payment ไม่มี bank integration
7. รับเงินบางส่วนได้ ยอดคงเหลือต้องชัดเจน; รับครบและปิดบิล → โต๊ะรอเคลียร์ → พนักงานกดเคลียร์ → โต๊ะว่าง
8. ย้ายโต๊ะ/รวมบิล/แยกบิลเป็นคำสั่งของหน้าร้านพร้อมยืนยัน ข้อมูลครัวและเวลาส่งเดิมไม่ถูกสร้างใหม่ ยอดรวมก่อนและหลังต้องเท่ากัน

## แบบข้อมูล 3NF

แยก “รอบที่ลูกค้านั่งโต๊ะ” (`table_sessions`) ออกจาก “กลุ่มรายการที่เรียกเก็บเงิน” (`bills`) เพื่อไม่เอาสถานะทำความสะอาดไปปนกับสถานะรับเงิน หนึ่งรอบมีหลายบิลจากการแยก และหนึ่งบิลมีหลายรอบจากการรวม

```mermaid
erDiagram
  tables ||--o{ table_sessions : has_rounds
  table_sessions ||--o{ orders : submitted_in
  orders ||--|{ order_items : contains
  order_items ||--o{ order_item_options : chosen_snapshot
  table_sessions ||--o{ bill_sessions : participates
  bills ||--|{ bill_sessions : serves
  bills ||--o{ bill_items : charges
  order_items ||--o{ bill_items : allocates_quantity
  bills ||--o{ payment_notices : customer_claims
  bills ||--o{ payments : staff_confirms
  bills ||--o| receipts : issues_once
  bills ||--o{ bill_events : audits
  table_sessions ||--o{ table_session_events : audits
  users ||--o{ payments : received_by
  users ||--o{ table_session_events : actor
  menu_items ||--o{ menu_required_ingredients : requires
  ingredients ||--o{ menu_required_ingredients : blocks_menu
  ingredients |o--o{ menu_options : controls_choice
  ingredients ||--o{ ingredient_availability_logs : logs
```

ตารางและคอลัมน์เดิมที่ไม่ระบุเปลี่ยนยึด [Data Dictionary](DATA_DICTIONARY.md) เปลี่ยนเฉพาะความหมาย/โครงสร้างที่กล่าวด้านล่าง เป็น logical specification ยังไม่ใช่ SQL migration ที่รันกับฐานจริง คอลัมน์ใหม่เป็น NOT NULL เว้นแต่กำกับ nullable; id ใหม่ใช้ BIGINT GENERATED AS IDENTITY; FK ต้องสร้าง index ฝั่งลูกและห้ามลบข้อมูลการเงินแบบ CASCADE

| Table | PK / candidate keys | Columns ที่เพิ่ม/เปลี่ยนและชนิดเป้าหมาย | กฎสำคัญ |
|---|---|---|---|
| table_sessions | id; qr_token UQ | status ENUM(open,awaiting_clear,closed); bill_requested_at; closed_at = เวลาเคลียร์; table_id FK nullableเฉพาะtakeaway | partial UQ(table_id) เมื่อ status<>closed จึงเปิดรอบใหม่ไม่ได้ขณะรอเคลียร์ |
| bills | id; bill_no UQ | bill_no VARCHAR(30), status ENUM(open,merged,closed), merged_into_id FK bills nullable, created_by FK users, created_at TIMESTAMPTZ, closed_by FK nullable, closed_at nullable, version INTEGER NOT NULL DEFAULT 1 | open: closed_at/merged_into_id NULL; closed: closed_at NOT NULL และ merged_into_id NULL; merged: ทั้งสอง NOT NULL; ยอดคำนวณจาก allocation/payments |
| bill_sessions | (bill_id,session_id) | ทั้งคู่ FK bills/table_sessions NOT NULL | join M:N แทนรายการ ID ใน JSON; ต้องเกี่ยวข้องกับทุกรอบของรายการในบิล |
| bill_items | id; UQ(bill_id,order_item_id) | bill_id FK, order_item_id FK, quantity SMALLINT>0 | Σ quantity ของทุกบิลสำหรับจานนั้นต้องเท่าจำนวนจานที่เรียกเก็บ; update ขณะ lock item+bill เท่านั้น |
| payments | id; UQ(received_by,idempotency_key) | bill_id FK แทน session_id UNIQUE; amount NUMERIC(10,2)>0, method cash/qr, cash_tendered NUMERIC nullable, received_by FK NOT NULL, paid_at, idempotency_key VARCHAR(100), request_hash CHAR(64) | 1 bill:N payments; amount ไม่เกินยอดคงเหลือ; cash_tendered>=amount ถ้าเงินสด; QR ห้ามมีเงินทอน |
| payment_notices | id | bill_id FK, session_id FK, method cash/qr, claimed_amount NUMERIC>0, state ENUM(pending,verified,rejected), created_at, reviewed_by FK nullable, reviewed_at nullable, reason TEXT nullable | เป็นคำแจ้ง ยังไม่เพิ่มยอดรับเงินจริง; verified/rejected ต้องมีผู้ตรวจและเวลา; rejection ต้องมีเหตุผล |
| receipts | id; bill_id UQ; receipt_no UQ | bill_id FK แทน session_id; total_amount NUMERIC, issued_at | ออกเมื่อปิดบิลที่ยอดคงเหลือ 0; snapshot เอกสาร ไม่สร้างใหม่ทุกครั้งที่รับบางส่วน |
| table_session_events | id | session_id FK, event_type(opened,moved,awaiting_clear,cleared), from_table_id FK nullable, to_table_id FK nullable, actor_id FK users, reason TEXT, occurred_at | ย้ายโต๊ะเก็บประวัติ โต๊ะเก่าและใหม่ยังอ้าง FK ได้แม้ปิดใช้งานใน master |
| bill_events | id | bill_id FK, related_bill_id FK nullable, event_type(created,merged,split,payment_confirmed,closed), actor_id FK, reason TEXT, occurred_at | audit การเงิน; ไม่ย้าย payment ที่ยืนยันแล้วข้ามบิลแบบเงียบ |
| menu_required_ingredients | (menu_item_id,ingredient_id) | สอง FK NOT NULL | วัตถุดิบจำเป็นของสูตรตายตัว เช่น ไข่; ไม่เก็บจำนวนหรือสูตรต้นทุน |
| ingredients | id; name UQ | availability ENUM(available,out); เลิกใช้ low ใน API ใหม่; category_id FK ingredient_categories nullable | เปิด/ปิดเท่านั้น ไม่เพิ่ม quantity_on_hand |
| ingredient_categories | id; name UQ | name VARCHAR(100),sort_order INTEGER,is_active BOOLEAN | หมวดเนื้อสัตว์/ไข่/ผัก/เครื่องดื่มในจอครัวและเจ้าของ |
| ingredient_availability_logs | id | ingredient_id FK,from_availability,to_availability,changed_by FK,changed_at TIMESTAMPTZ,reason TEXT nullable | นับเหตุการณ์ available→out เท่านั้น ไม่เพิ่มจำนวนเมื่อกดซ้ำสถานะเดิม |
| menu_options | id | ingredient_id FK เดิม; ราคาตัวเลือกผูกเมนูเดิม | ไม่ใช้ชื่อวัตถุดิบเป็น FK; rename วัตถุดิบไม่ทำให้ link หลุด |
| members / point_logs | ไม่มีใน target | ไม่ส่ง member_id/points/baht_per_point ใน API ใหม่ | ย้ายข้อมูล legacy ไป archive ตาม retention ที่ทีมตกลงก่อนเลิกใช้; ไม่ลบข้อมูลจริงใน TASK-02 |

3NF: bill_sessions และ menu_required_ingredients ใช้ composite PK โดยไม่มี attribute ที่ขึ้นกับบางส่วน; bill_items.quantity ขึ้นกับคู่ bill+item ทั้งคู่; payment อ้าง bill ไม่คัดชื่อโต๊ะ/ชื่อพนักงานซ้ำ; audit/snapshot เป็นข้อเท็จจริง ณ เหตุการณ์ไม่ใช่การ mirror ค่าปัจจุบัน ยอดคงเหลือและสถานะ paid คำนวณได้จาก records ไม่เก็บยอดซ้ำหลายตาราง

## State machines / การตีความใน UX

| Entity | State | เงื่อนไขออกจากสถานะ |
|---|---|---|
| Item | pending→cooking→ready→served; pending→cancelled | ตรวจบทบาท + lock; ยกเลิกได้ก่อน claim เท่านั้น |
| Bill | open→closed หรือ open→merged | received_total=charge_total, ไม่มี pending/cooking/ready, ไม่มี notice pending ที่ต้องตรวจ |
| Payment display | unpaid / awaiting_verification / partially_paid / paid | derived จาก charges, confirmed payments และ pending notices; “แจ้งจ่ายแล้ว” ไม่เท่ากับ paid |
| Session | open→awaiting_clear→closed | bills ที่เกี่ยวข้องทั้งหมดเป็น closed/merged จึงรอเคลียร์; พนักงานกด clear จึงปิดรอบจริง |
| Table display | ว่าง / กำลังใช้บริการ / รอเคลียร์ | derived จาก active session ไม่เก็บ flag ว่างที่อาจขัดกับ session |

QR ช่วง open ใช้สั่งได้ถ้ายังไม่เรียกบิล; ช่วง awaiting_clear อ่านผลชำระ/ใบเสร็จได้ แต่เขียนอะไรเพิ่มไม่ได้; closed ใช้ไม่ได้ทุกคำขอ QR รอบใหม่สร้างหลังเคลียร์เท่านั้น รุ่น current ยังใช้กฎปิดรอบแล้วเพิกถอนทันที

## Transaction และเงื่อนไขปฏิเสธ

- **Move:** lock session และโต๊ะทั้งสองตาม ID, ปลายทางต้องว่าง; เปลี่ยน table_id และเพิ่ม event; ไม่เปลี่ยน created_at ของจานหรือ QR รอบนั้น; printed QR โต๊ะเก่า resolve ไม่พบรอบ ส่วนลูกค้าที่ถือ token เดิมยังอยู่รอบเดิม
- **Merge:** lock bills ตาม ID; อนุญาตบิล open ที่ยังไม่มี confirmed payments/pending notices; ย้าย allocation เข้า bill เป้าหมายและเพิ่ม bill_sessions ที่ขาด; source bill ปิดเชิงรวมโดย audit ไม่ออก receipt รับเงิน; จำนวน/ยอดรวมอนุรักษ์; source เปลี่ยนเป็น merged และ merged_into_id ชี้บิลเป้าหมาย พร้อม closed_at; เปิดดูบิลเดิมให้ชี้ต่อไปบิลใหม่; ห้าม merge เข้าตัวเอง/บิล merged และตรวจไม่ให้เกิดวงรอบ
- **Split:** เลือก quantity ของ bill_items ไม่เกินที่อยู่ใน source; source ต้องเหลือรายการและยังไม่มี confirmed payment/pending notice; destination สร้าง bill ใหม่; Σ allocation ก่อน/หลังเท่าเดิมและเชื่อม bill_sessions; สถานะครัวและราคา snapshot ไม่เปลี่ยน
- **Partial payment:** lock bill, ตรวจ version และ balance; เก็บ amount เป็นสตางค์จาก request แปลง Decimal ใน server; ห้าม amount>balance; เงินสดมี cash_tendered และแสดงเงินทอน; QR ไม่มีการตรวจธนาคารอัตโนมัติ
- **Idempotency:** received_by+Idempotency-Key unique; เก็บ hash ของ method/path/body canonical; key เดิม payload เดิมคืน payment เดิม, payload ต่าง 409 IDEMPOTENCY_CONFLICT; ห้ามแค่ปฏิเสธ key ซ้ำแล้วรับเงินซ้ำด้วย key ใหม่จากการ retry อัตโนมัติ
- **Close:** balance=0, ทุกรายการส่งมอบแล้วหรือ cancelled; ออก receipt ครั้งเดียว; รอบที่เกี่ยวข้องไม่มีบิลอื่นเปิดจึงเปลี่ยน awaiting_clear; takeover/move/clear ไม่แก้ยอดรับเงินจริง
- **Cancel:** lock item+allocation+bills; pending เท่านั้น; ถ้ามี confirmed payment บน bill ที่เกี่ยวข้อง ให้ 409 PAYMENT_LOCKED เพราะ refund ยังอยู่นอกขอบเขต
- **Availability:** status มีสองค่า; ตัวเลือกหมดห้ามส่ง; required ingredient ของเมนูหมดทำให้เมนูสั่งไม่ได้; server ตรวจซ้ำใน transaction ไม่เชื่อค่าจากตะกร้า

Cross-row constraints เช่น Σ allocation ต้องทำ service transaction และ DB constraint trigger ที่ตรวจตอน commit; CHECK รายแถวอย่างเดียวไม่พอ ต้องมี concurrency test ก่อนถือว่าพัฒนาเสร็จ

## Reports 4 ด้าน

1. ยอดขาย/รายรับรายจ่าย: ยอดรับเงินจริงรวม payments ที่ยืนยัน แยก cash/qr; ยอดขายบิลปิดรวม receipts; เปิดเผยนิยามให้ชัดเมื่อมีรับบางส่วน; กำไรเบื้องต้น = ยอดขายบิลปิด − ค่าใช้จ่ายที่บันทึก ไม่ใช่งบกำไรสุทธิ
2. เมนูขายดี/ทำเงิน: จำนวนจานที่ไม่ cancelled และมูลค่า snapshot พร้อม filter วันที่/สถานะส่งมอบ; การแยกบิลไม่เพิ่มจำนวนจานในรายงาน (นับ order_items ไม่ join allocations ซ้ำ)
3. แนวโน้ม/เหตุการณ์หมด: SMA7 daily quantity และ available→out events; การกด out ซ้ำไม่เพิ่มความถี่; ไม่แสดงเป็นปริมาณวัตถุดิบคงเหลือ
4. ช่วงขายดี: จำนวน orders ตามเวลาส่งสำหรับ “จำนวนออเดอร์” และ order_items สำหรับ “จำนวนจาน” ต้องติดป้ายต่างกัน; ข้อมูลปัจจุบัน peak-hours นับ items จึงต้องคงชื่อให้ตรงข้อมูล

## Target events

Envelope: `{event_id,event,aggregate_type,aggregate_id,version,occurred_at,data}`; persist outbox ใน transaction แล้วส่งไปเฉพาะช่องที่มีสิทธิ์ ให้ client reload snapshot หาก version ขาด

| Event | Data หลัก | Destination |
|---|---|---|
| payment.notice_created | notice_id,bill_id,session_id,method,claimed_amount_satang | front |
| payment.confirmed | payment_id,bill_id,amount_satang,balance_satang,payment_status | front และ sessions ที่อยู่ใน bill_sessions |
| bill.closed | bill_id,receipt_no,amount_satang | front และ sessions ที่เกี่ยวข้อง |
| table.awaiting_clear / table.cleared | session_id,table_no,status | front |
| item.overdue | order_item_id,session_id,waiting_seconds,status,message_key | front,kitchen,session ของจาน |
| session.moved | session_id,from_table_no,to_table_no | front,kitchen,session นั้น |
| bill.merged / bill.split | source_bill_id,target_bill_ids,version | front และ sessions ที่เกี่ยวข้อง |

## ลำดับ migration / ส่งต่องาน

1. Backup + restore rehearsal; เพิ่มตาราง bills/allocations/events โดยยังไม่แตะประวัติเดิม
2. สร้าง bill หนึ่งใบต่อรอบเดิมและ bill_item ตาม order_items; backfill confirmed payments/receipts ไป bill_id ตรวจยอดเท่ากันทุกบิล
3. dual-read verification และ feature flag ก่อนเปิด /api/v2; current /api/v1 ยังไม่เปลี่ยนโดยเงียบ
4. เปิด payment confirmation/partial/clear ก่อน move/merge/split; เพิ่ม concurrent tests และการอนุรักษ์ยอด
5. เปลี่ยน ingredient status เป็น binary, ผูกสูตรตายตัว, เก็บ availability logs; ปิด legacy loyalty หลังแผน archive ได้รับการยืนยัน

Task-02 ออกแบบและระบุข้อจำกัดนี้; task ฟังก์ชันต้องมี migration/downstream UI/integration tests แยก ไม่ปิดงานจาก Figma prototype เพียงอย่างเดียว
