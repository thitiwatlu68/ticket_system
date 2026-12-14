# เทียบฐานสาขา dev กับ local

Source: [db/schema.sql บน dev](https://github.com/smartorderproject/smart_order/blob/dev/db/schema.sql) / blob `c8292533d5540c8460d69d33b361f79c20941f32`

เก็บ snapshot ไว้ `dev-schema-reference.sql`; diff เต็มอยู่ `dev-local-schema.diff` จึงตรวจซ้ำได้แม้ dev เปลี่ยนในอนาคต ไม่ได้แก้ไฟล์บน GitHub

- dev มี 13 ตารางใน schema.sql; local schema มี 20 ตาราง
- ตารางเพิ่มใน local schema: app_settings, availability_logs, expense_categories, expenses, ingredients, members, point_logs
- ตารางที่หายจาก local schema: ไม่มี
- `menu_options.ingredient_id` เพิ่ม FK ไป `ingredients` ใน local; ทำให้เปิด/ปิดวัตถุดิบกระทบตัวเลือกจริง
- `table_sessions.member_id`, stock_status, ค่าใช้จ่าย/ประวัติของหมด และ indexes/reporting เป็นส่วนต่อเติมจากเดโม v2
- live DB มี `catalog_migrations` เพิ่มจาก migration script จึงมีจำนวนตารางต่างจาก schema.sql อีกหนึ่งตาราง
- schema dev ยังไม่มีส่วนหลังร้านและแท็กวัตถุดิบครบตาม acceptance ของ Issue #3; Data Dictionary จึงอธิบาย local ที่เพิ่มแล้ว พร้อมเปิดเผยความต่างแทนการอ้างว่าตรง dev ทุกบรรทัด
- แบบเป้าหมายตัด loyalty, เปลี่ยนวัตถุดิบเป็นเปิด/ปิด, แยกรอบให้บริการออกจากบิล และรองรับ partial/merge/split/move/clear เป็นงานออกแบบใน TARGET_DESIGN ไม่ได้แก้ schema dev โดยอัตโนมัติ
