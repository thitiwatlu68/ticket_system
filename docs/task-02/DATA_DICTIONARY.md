# Data Dictionary — โครงสร้างฐานข้อมูลปัจจุบัน

สร้างจาก PostgreSQL catalog: 21 ตาราง / 127 คอลัมน์ รวมตาราง legacy และตารางเทคนิค ไม่ export แถวข้อมูลธุรกิจ

ชื่อ/ชนิด/NULL/default/PK/FK/unique/check/index มาจาก `database-current.json` โดยตรง SQL อ้างอิงคือ `db/schema.sql` + migration ตัวเลือกวัตถุดิบ

เงิน NUMERIC เก็บเป็นบาท; เวลา TIMESTAMPTZ เก็บ instant และแสดง Asia/Bangkok; FK ที่ไม่ระบุ ON DELETE ใช้ NO ACTION; CASCADE ที่มีจริงแสดงใน constraints ด้านล่าง

## ENUM

| ชนิด | ค่า |
|---|---|
| availability | available, sold_out |
| item_status | pending, cooking, ready, served, cancelled |
| payment_method | cash, qr |
| session_status | open, bill_requested, closed |
| session_type | dine_in, takeaway |
| stock_status | available, low, out |
| user_role | front_staff, kitchen, owner |

## app_settings

การตั้งค่า key/value ที่เจ้าของปรับได้

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| key | character varying(50) | ไม่ | `—` | PK | คีย์การตั้งค่า |
| value | character varying(200) | ไม่ | `—` | — | ค่าการตั้งค่าแบบข้อความ; API validate ชนิดก่อนเขียน |
| description | text | ได้ | `—` | — | คำอธิบายการตั้งค่า |

Constraints:

- `app_settings_pkey` — `PRIMARY KEY (key)`

Indexes:

- `CREATE UNIQUE INDEX app_settings_pkey ON public.app_settings USING btree (key)`

## availability_logs

ประวัติเปิด/ปิดเมนู ใช้นับความถี่ของหมด

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('availability_logs_id_seq'::regclass)` | FK,FK,PK | รหัสแถวที่ระบบกำหนด |
| menu_item_id | integer | ไม่ | `—` | FK | เมนูต้นทาง; ไม่ใช้ราคาปัจจุบันทับ snapshot |
| status | availability | ไม่ | `—` | — | สถานะตาม enum ของตาราง (ดูส่วน enum) |
| changed_by | integer | ได้ | `—` | FK | ผู้ใช้ที่เปลี่ยนสถานะ |
| changed_at | timestamp with time zone | ไม่ | `now()` | — | เวลาบันทึกการเปลี่ยนแปลง |

Constraints:

- `availability_logs_changed_by_fkey` — `FOREIGN KEY (changed_by) REFERENCES users(id)`
- `availability_logs_menu_item_id_fkey` — `FOREIGN KEY (menu_item_id) REFERENCES menu_items(id) ON DELETE CASCADE`
- `availability_logs_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE UNIQUE INDEX availability_logs_pkey ON public.availability_logs USING btree (id)`
- `CREATE INDEX idx_avail_logs ON public.availability_logs USING btree (menu_item_id, changed_at)`

## catalog_migrations

ตารางเทคนิค: migration catalog ที่รันแล้ว ไม่ใช่ข้อมูลธุรกิจ

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| name | text | ไม่ | `—` | PK | ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration |
| applied_at | timestamp with time zone | ไม่ | `now()` | — | เวลาที่ migration นี้สำเร็จ |

Constraints:

- `catalog_migrations_pkey` — `PRIMARY KEY (name)`

Indexes:

- `CREATE UNIQUE INDEX catalog_migrations_pkey ON public.catalog_migrations USING btree (name)`

## categories

หมวดอาหาร

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('categories_id_seq'::regclass)` | PK | รหัสแถวที่ระบบกำหนด |
| name | character varying(100) | ไม่ | `—` | UQ | ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration |
| sort_order | integer | ไม่ | `0` | — | ลำดับแสดงหมวด |
| is_active | boolean | ไม่ | `true` | — | เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก |

Constraints:

- `categories_name_key` — `UNIQUE (name)`
- `categories_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE UNIQUE INDEX categories_name_key ON public.categories USING btree (name)`
- `CREATE UNIQUE INDEX categories_pkey ON public.categories USING btree (id)`

## expense_categories

หมวดค่าใช้จ่ายหลังร้าน

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('expense_categories_id_seq'::regclass)` | PK | รหัสแถวที่ระบบกำหนด |
| name | character varying(100) | ไม่ | `—` | UQ | ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration |
| is_active | boolean | ไม่ | `true` | — | เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก |

Constraints:

- `expense_categories_name_key` — `UNIQUE (name)`
- `expense_categories_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE UNIQUE INDEX expense_categories_name_key ON public.expense_categories USING btree (name)`
- `CREATE UNIQUE INDEX expense_categories_pkey ON public.expense_categories USING btree (id)`

## expenses

ค่าใช้จ่ายรายวันแบบภาพรวม

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('expenses_id_seq'::regclass)` | FK,FK,PK | รหัสแถวที่ระบบกำหนด |
| expense_date | date | ไม่ | `—` | — | วันที่ค่าใช้จ่ายตามปฏิทินร้าน |
| category_id | integer | ไม่ | `—` | FK | หมวดอาหารหรือค่าใช้จ่ายตาม FK ของตาราง |
| amount | numeric(10,2) | ไม่ | `—` | — | จำนวนเงินบาท |
| note | text | ได้ | `—` | — | รายละเอียดเพิ่มเติมหรือหมายเหตุ |
| created_by | integer | ได้ | `—` | FK | ผู้ใช้ที่บันทึกข้อมูล |
| created_at | timestamp with time zone | ไม่ | `now()` | — | เวลาสร้างแถว |

Constraints:

- `expenses_amount_check` — `CHECK ((amount > (0)::numeric))`
- `expenses_category_id_fkey` — `FOREIGN KEY (category_id) REFERENCES expense_categories(id)`
- `expenses_created_by_fkey` — `FOREIGN KEY (created_by) REFERENCES users(id)`
- `expenses_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE UNIQUE INDEX expenses_pkey ON public.expenses USING btree (id)`
- `CREATE INDEX idx_expenses_date ON public.expenses USING btree (expense_date)`

## ingredients

สถานะวัตถุดิบ ไม่เก็บจำนวนคงคลัง/ต้นทุนต่อสูตร

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('ingredients_id_seq'::regclass)` | PK,FK | รหัสแถวที่ระบบกำหนด |
| name | character varying(100) | ไม่ | `—` | UQ | ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration |
| unit | character varying(20) | ไม่ | `'หน่วย'::character varying` | — | หน่วยแสดงวัตถุดิบ ไม่ใช่จำนวนคงคลัง |
| status | stock_status | ไม่ | `'available'::stock_status` | — | สถานะตาม enum ของตาราง (ดูส่วน enum) |
| is_active | boolean | ไม่ | `true` | — | เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก |
| updated_by | integer | ได้ | `—` | FK | ผู้ใช้ที่แก้ไขล่าสุด |
| updated_at | timestamp with time zone | ไม่ | `now()` | — | เวลาแก้ไขล่าสุด |

Constraints:

- `ingredients_name_key` — `UNIQUE (name)`
- `ingredients_pkey` — `PRIMARY KEY (id)`
- `ingredients_updated_by_fkey` — `FOREIGN KEY (updated_by) REFERENCES users(id)`

Indexes:

- `CREATE UNIQUE INDEX ingredients_name_key ON public.ingredients USING btree (name)`
- `CREATE UNIQUE INDEX ingredients_pkey ON public.ingredients USING btree (id)`

## members

LEGACY สมาชิก/PDPA; ตัดออกจากแบบเป้าหมาย

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('members_id_seq'::regclass)` | PK | รหัสแถวที่ระบบกำหนด (legacy) |
| phone | character varying(15) | ไม่ | `—` | UQ | เบอร์สมาชิกเดิม; ข้อมูลส่วนบุคคล (legacy) |
| display_name | character varying(100) | ได้ | `—` | — | ชื่อแสดงของสมาชิกเดิม (legacy) |
| points | integer | ไม่ | `0` | — | จำนวนแต้มในระบบเดิม (legacy) |
| pdpa_consent_at | timestamp with time zone | ไม่ | `—` | — | เวลายินยอมของสมาชิกเดิม (legacy) |
| created_at | timestamp with time zone | ไม่ | `now()` | — | เวลาสร้างแถว (legacy) |

Constraints:

- `members_phone_key` — `UNIQUE (phone)`
- `members_pkey` — `PRIMARY KEY (id)`
- `members_points_check` — `CHECK ((points >= 0))`

Indexes:

- `CREATE UNIQUE INDEX members_phone_key ON public.members USING btree (phone)`
- `CREATE UNIQUE INDEX members_pkey ON public.members USING btree (id)`

## menu_items

เมนูและราคาฐานปัจจุบัน

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('menu_items_id_seq'::regclass)` | FK,PK | รหัสแถวที่ระบบกำหนด |
| category_id | integer | ไม่ | `—` | FK | หมวดอาหารหรือค่าใช้จ่ายตาม FK ของตาราง |
| name | character varying(150) | ไม่ | `—` | — | ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration |
| price | numeric(10,2) | ไม่ | `—` | — | ราคาฐานเมนูปัจจุบัน หน่วยบาท |
| availability | availability | ไม่ | `'available'::availability` | — | สถานะเปิดขายเมนู available/sold_out |
| is_active | boolean | ไม่ | `true` | — | เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก |
| created_at | timestamp with time zone | ไม่ | `now()` | — | เวลาสร้างแถว |

Constraints:

- `menu_items_category_id_fkey` — `FOREIGN KEY (category_id) REFERENCES categories(id)`
- `menu_items_pkey` — `PRIMARY KEY (id)`
- `menu_items_price_check` — `CHECK ((price >= (0)::numeric))`

Indexes:

- `CREATE INDEX idx_menu_items_category ON public.menu_items USING btree (category_id)`
- `CREATE UNIQUE INDEX menu_items_pkey ON public.menu_items USING btree (id)`

## menu_option_groups

กฎกลุ่มตัวเลือกของเมนู: บังคับ/จำนวนสูงสุด

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('menu_option_groups_id_seq'::regclass)` | FK,PK | รหัสแถวที่ระบบกำหนด |
| menu_item_id | integer | ไม่ | `—` | FK | เมนูต้นทาง; ไม่ใช้ราคาปัจจุบันทับ snapshot |
| name | character varying(100) | ไม่ | `—` | — | ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration |
| is_required | boolean | ไม่ | `false` | — | ต้องเลือกตัวเลือกในกลุ่มนี้หรือไม่ |
| max_select | smallint | ไม่ | `1` | — | จำนวนตัวเลือกสูงสุดของกลุ่ม |

Constraints:

- `menu_option_groups_max_select_check` — `CHECK ((max_select >= 1))`
- `menu_option_groups_menu_item_id_fkey` — `FOREIGN KEY (menu_item_id) REFERENCES menu_items(id) ON DELETE CASCADE`
- `menu_option_groups_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE UNIQUE INDEX menu_option_groups_pkey ON public.menu_option_groups USING btree (id)`

## menu_options

ตัวเลือกและราคาเพิ่ม พร้อม FK ไปวัตถุดิบเมื่อเกี่ยวข้อง

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('menu_options_id_seq'::regclass)` | FK,FK,PK | รหัสแถวที่ระบบกำหนด |
| group_id | integer | ไม่ | `—` | FK | กลุ่มตัวเลือกต้นสังกัด |
| name | character varying(100) | ไม่ | `—` | — | ชื่อรายการในตารางข้อมูลหลัก; ใน catalog_migrations คือชื่อ migration |
| extra_price | numeric(10,2) | ไม่ | `0` | — | ราคาเพิ่มต่อหน่วย; ใน order_item_options เป็น snapshot |
| is_active | boolean | ไม่ | `true` | — | เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก |
| ingredient_id | integer | ได้ | `—` | FK | วัตถุดิบที่ควบคุมการเปิด/ปิดตัวเลือก; NULL หากไม่ผูก |

Constraints:

- `menu_options_extra_price_check` — `CHECK ((extra_price >= (0)::numeric))`
- `menu_options_group_id_fkey` — `FOREIGN KEY (group_id) REFERENCES menu_option_groups(id) ON DELETE CASCADE`
- `menu_options_ingredient_id_fkey` — `FOREIGN KEY (ingredient_id) REFERENCES ingredients(id)`
- `menu_options_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE UNIQUE INDEX menu_options_pkey ON public.menu_options USING btree (id)`

## order_item_options

ตัวเลือกที่ลูกค้าสั่งและราคา ณ ตอนสั่ง

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('order_item_options_id_seq'::regclass)` | FK,FK,PK | รหัสแถวที่ระบบกำหนด |
| order_item_id | integer | ไม่ | `—` | FK | รายการอาหารรายจานที่อ้างอิง |
| option_id | integer | ได้ | `—` | FK | ตัวเลือกต้นทางที่อ้างอิง; snapshot ยังคงเก็บแยก |
| option_name | character varying(100) | ไม่ | `—` | — | ชื่อตัวเลือก ณ เวลาสั่ง (snapshot) |
| extra_price | numeric(10,2) | ไม่ | `0` | — | ราคาเพิ่มต่อหน่วย; ใน order_item_options เป็น snapshot |

Constraints:

- `order_item_options_extra_price_check` — `CHECK ((extra_price >= (0)::numeric))`
- `order_item_options_option_id_fkey` — `FOREIGN KEY (option_id) REFERENCES menu_options(id)`
- `order_item_options_order_item_id_fkey` — `FOREIGN KEY (order_item_id) REFERENCES order_items(id) ON DELETE CASCADE`
- `order_item_options_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE INDEX idx_item_options_item ON public.order_item_options USING btree (order_item_id)`
- `CREATE UNIQUE INDEX order_item_options_pkey ON public.order_item_options USING btree (id)`

## order_items

จานอาหาร: snapshot ราคาและสถานะรายจาน

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('order_items_id_seq'::regclass)` | FK,FK,FK,FK,PK | รหัสแถวที่ระบบกำหนด |
| order_id | integer | ไม่ | `—` | FK | ออเดอร์ที่เกิดจากการส่งหนึ่งครั้ง |
| menu_item_id | integer | ได้ | `—` | FK | เมนูต้นทาง; ไม่ใช้ราคาปัจจุบันทับ snapshot |
| item_name | character varying(150) | ไม่ | `—` | — | ชื่อเมนู ณ เวลาสั่ง (snapshot) |
| unit_price | numeric(10,2) | ไม่ | `—` | — | ราคาฐานต่อจาน ณ เวลาสั่ง (snapshot) |
| quantity | smallint | ไม่ | `—` | — | จำนวนจานต่อรายการ |
| note | text | ได้ | `—` | — | รายละเอียดเพิ่มเติมหรือหมายเหตุ |
| status | item_status | ไม่ | `'pending'::item_status` | — | สถานะตาม enum ของตาราง (ดูส่วน enum) |
| claimed_by | integer | ได้ | `—` | FK | ผู้ใช้ครัวที่รับทำ |
| created_at | timestamp with time zone | ไม่ | `now()` | — | เวลาสร้างแถว |
| cooking_at | timestamp with time zone | ได้ | `—` | — | เวลารับทำอาหาร |
| ready_at | timestamp with time zone | ได้ | `—` | — | เวลาทำอาหารเสร็จ |
| served_at | timestamp with time zone | ได้ | `—` | — | เวลาพนักงานกดเสิร์ฟ |
| cancelled_at | timestamp with time zone | ได้ | `—` | — | เวลายกเลิก |
| cancelled_by | integer | ได้ | `—` | FK | ผู้ใช้ที่ยกเลิก; NULL เมื่อเป็นลูกค้า |
| cancel_reason | text | ได้ | `—` | — | เหตุผลการยกเลิกรายการ |

Constraints:

- `chk_cancel_fields` — `CHECK (((status <> 'cancelled'::item_status) OR ((cancelled_at IS NOT NULL) AND (cancel_reason IS NOT NULL))))`
- `order_items_cancelled_by_fkey` — `FOREIGN KEY (cancelled_by) REFERENCES users(id)`
- `order_items_claimed_by_fkey` — `FOREIGN KEY (claimed_by) REFERENCES users(id)`
- `order_items_menu_item_id_fkey` — `FOREIGN KEY (menu_item_id) REFERENCES menu_items(id)`
- `order_items_order_id_fkey` — `FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE`
- `order_items_pkey` — `PRIMARY KEY (id)`
- `order_items_quantity_check` — `CHECK ((quantity > 0))`
- `order_items_unit_price_check` — `CHECK ((unit_price >= (0)::numeric))`

Indexes:

- `CREATE INDEX idx_items_created ON public.order_items USING btree (created_at)`
- `CREATE INDEX idx_items_order ON public.order_items USING btree (order_id)`
- `CREATE INDEX idx_items_status_created ON public.order_items USING btree (status, created_at)`
- `CREATE UNIQUE INDEX order_items_pkey ON public.order_items USING btree (id)`

## order_status_logs

ประวัติการเปลี่ยนสถานะและผู้กระทำ

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('order_status_logs_id_seq'::regclass)` | FK,FK,PK | รหัสแถวที่ระบบกำหนด |
| order_item_id | integer | ไม่ | `—` | FK | รายการอาหารรายจานที่อ้างอิง |
| from_status | item_status | ได้ | `—` | — | สถานะก่อนเปลี่ยน; NULL สำหรับรายการสร้างใหม่ |
| to_status | item_status | ไม่ | `—` | — | สถานะหลังเปลี่ยน |
| changed_by | integer | ได้ | `—` | FK | ผู้ใช้ที่เปลี่ยนสถานะ |
| reason | text | ได้ | `—` | — | เหตุผลแก้สถานะ/ประวัติแต้ม |
| changed_at | timestamp with time zone | ไม่ | `now()` | — | เวลาบันทึกการเปลี่ยนแปลง |

Constraints:

- `order_status_logs_changed_by_fkey` — `FOREIGN KEY (changed_by) REFERENCES users(id)`
- `order_status_logs_order_item_id_fkey` — `FOREIGN KEY (order_item_id) REFERENCES order_items(id) ON DELETE CASCADE`
- `order_status_logs_pkey` — `PRIMARY KEY (id)`

Indexes:

- `CREATE INDEX idx_status_logs_item ON public.order_status_logs USING btree (order_item_id)`
- `CREATE UNIQUE INDEX order_status_logs_pkey ON public.order_status_logs USING btree (id)`

## orders

การส่งออเดอร์หนึ่งครั้งในรอบบิล

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('orders_id_seq'::regclass)` | PK,FK,FK | รหัสแถวที่ระบบกำหนด |
| session_id | integer | ไม่ | `—` | FK | รอบบิลที่อ้างอิง |
| placed_by | integer | ได้ | `—` | FK | พนักงานที่สั่งแทน; NULL เมื่อสั่งโดยลูกค้า |
| note | text | ได้ | `—` | — | รายละเอียดเพิ่มเติมหรือหมายเหตุ |
| created_at | timestamp with time zone | ไม่ | `now()` | — | เวลาสร้างแถว |

Constraints:

- `orders_pkey` — `PRIMARY KEY (id)`
- `orders_placed_by_fkey` — `FOREIGN KEY (placed_by) REFERENCES users(id)`
- `orders_session_id_fkey` — `FOREIGN KEY (session_id) REFERENCES table_sessions(id)`

Indexes:

- `CREATE INDEX idx_orders_created ON public.orders USING btree (created_at)`
- `CREATE INDEX idx_orders_session ON public.orders USING btree (session_id)`
- `CREATE UNIQUE INDEX orders_pkey ON public.orders USING btree (id)`

## payments

ยืนยันรับเงินจริง; รุ่นปัจจุบันหนึ่งครั้งต่อรอบ

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('payments_id_seq'::regclass)` | PK,FK,FK | รหัสแถวที่ระบบกำหนด |
| session_id | integer | ไม่ | `—` | FK,UQ | รอบบิลที่อ้างอิง |
| method | payment_method | ไม่ | `—` | — | ช่องทางเงินสด cash หรือ QR qr |
| amount | numeric(10,2) | ไม่ | `—` | — | จำนวนเงินบาท |
| received_by | integer | ได้ | `—` | FK | พนักงานผู้ยืนยันรับเงิน |
| paid_at | timestamp with time zone | ไม่ | `now()` | — | เวลาที่พนักงานยืนยันรับเงิน |

Constraints:

- `payments_amount_check` — `CHECK ((amount >= (0)::numeric))`
- `payments_pkey` — `PRIMARY KEY (id)`
- `payments_received_by_fkey` — `FOREIGN KEY (received_by) REFERENCES users(id)`
- `payments_session_id_fkey` — `FOREIGN KEY (session_id) REFERENCES table_sessions(id)`
- `payments_session_id_key` — `UNIQUE (session_id)`

Indexes:

- `CREATE INDEX idx_payments_paid_at ON public.payments USING btree (paid_at)`
- `CREATE UNIQUE INDEX payments_pkey ON public.payments USING btree (id)`
- `CREATE UNIQUE INDEX payments_session_id_key ON public.payments USING btree (session_id)`

## point_logs

LEGACY ประวัติแต้ม; ตัดออกจากแบบเป้าหมาย

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('point_logs_id_seq'::regclass)` | FK,PK,FK | รหัสแถวที่ระบบกำหนด (legacy) |
| member_id | integer | ไม่ | `—` | FK | สมาชิกเดิมที่ผูกกับรอบหรือประวัติแต้ม (legacy) |
| session_id | integer | ได้ | `—` | FK | รอบบิลที่อ้างอิง (legacy) |
| points | integer | ไม่ | `—` | — | จำนวนแต้มในระบบเดิม (legacy) |
| reason | character varying(100) | ไม่ | `—` | — | เหตุผลแก้สถานะ/ประวัติแต้ม (legacy) |
| created_at | timestamp with time zone | ไม่ | `now()` | — | เวลาสร้างแถว (legacy) |

Constraints:

- `point_logs_member_id_fkey` — `FOREIGN KEY (member_id) REFERENCES members(id)`
- `point_logs_pkey` — `PRIMARY KEY (id)`
- `point_logs_session_id_fkey` — `FOREIGN KEY (session_id) REFERENCES table_sessions(id)`

Indexes:

- `CREATE UNIQUE INDEX point_logs_pkey ON public.point_logs USING btree (id)`

## receipts

ใบเสร็จหลังรับเงิน; หนึ่งใบต่อรอบ

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('receipts_id_seq'::regclass)` | PK,FK | รหัสแถวที่ระบบกำหนด |
| session_id | integer | ไม่ | `—` | FK,UQ | รอบบิลที่อ้างอิง |
| receipt_no | character varying(30) | ไม่ | `—` | UQ | เลขใบเสร็จที่ไม่ซ้ำ |
| total_amount | numeric(10,2) | ไม่ | `—` | — | ยอดรวมใบเสร็จ ณ เวลาออก |
| issued_at | timestamp with time zone | ไม่ | `now()` | — | เวลาออกใบเสร็จ |

Constraints:

- `receipts_pkey` — `PRIMARY KEY (id)`
- `receipts_receipt_no_key` — `UNIQUE (receipt_no)`
- `receipts_session_id_fkey` — `FOREIGN KEY (session_id) REFERENCES table_sessions(id)`
- `receipts_session_id_key` — `UNIQUE (session_id)`
- `receipts_total_amount_check` — `CHECK ((total_amount >= (0)::numeric))`

Indexes:

- `CREATE UNIQUE INDEX receipts_pkey ON public.receipts USING btree (id)`
- `CREATE UNIQUE INDEX receipts_receipt_no_key ON public.receipts USING btree (receipt_no)`
- `CREATE UNIQUE INDEX receipts_session_id_key ON public.receipts USING btree (session_id)`

## table_sessions

รอบให้บริการหนึ่งครั้ง; รวมยอดออเดอร์หลายครั้งในรอบเดียว

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('table_sessions_id_seq'::regclass)` | FK,FK,FK,PK,FK | รหัสแถวที่ระบบกำหนด |
| table_id | integer | ได้ | `—` | FK | โต๊ะจริงของรอบ; NULL สำหรับกลับบ้าน |
| type | session_type | ไม่ | `'dine_in'::session_type` | — | ชนิดรอบ dine_in/takeaway |
| qr_token | character varying(64) | ไม่ | `—` | UQ | capability secret ของรอบ; ไม่ใส่ใน log/รายงานทั่วไป |
| status | session_status | ไม่ | `'open'::session_status` | — | สถานะตาม enum ของตาราง (ดูส่วน enum) |
| opened_by | integer | ได้ | `—` | FK | พนักงานที่เปิดรอบ |
| opened_at | timestamp with time zone | ไม่ | `now()` | — | เวลาเปิดรอบให้บริการ |
| bill_requested_at | timestamp with time zone | ได้ | `—` | — | เวลาที่ลูกค้าเรียกเช็กบิล |
| closed_by | integer | ได้ | `—` | FK | ผู้ใช้ที่ปิดรอบบิล |
| closed_at | timestamp with time zone | ได้ | `—` | — | เวลาปิดรอบบิล |
| member_id | integer | ได้ | `—` | FK | สมาชิกเดิมที่ผูกกับรอบหรือประวัติแต้ม (legacy) |

Constraints:

- `chk_session_closed` — `CHECK (((status = 'closed'::session_status) = (closed_at IS NOT NULL)))`
- `chk_session_table` — `CHECK ((((type = 'dine_in'::session_type) AND (table_id IS NOT NULL)) OR ((type = 'takeaway'::session_type) AND (table_id IS NULL))))`
- `table_sessions_closed_by_fkey` — `FOREIGN KEY (closed_by) REFERENCES users(id)`
- `table_sessions_member_id_fkey` — `FOREIGN KEY (member_id) REFERENCES members(id)`
- `table_sessions_opened_by_fkey` — `FOREIGN KEY (opened_by) REFERENCES users(id)`
- `table_sessions_pkey` — `PRIMARY KEY (id)`
- `table_sessions_qr_token_key` — `UNIQUE (qr_token)`
- `table_sessions_table_id_fkey` — `FOREIGN KEY (table_id) REFERENCES tables(id)`

Indexes:

- `CREATE INDEX idx_sessions_status ON public.table_sessions USING btree (status)`
- `CREATE UNIQUE INDEX table_sessions_pkey ON public.table_sessions USING btree (id)`
- `CREATE UNIQUE INDEX table_sessions_qr_token_key ON public.table_sessions USING btree (qr_token)`
- `CREATE UNIQUE INDEX uq_one_active_session_per_table ON public.table_sessions USING btree (table_id) WHERE ((status <> 'closed'::session_status) AND (table_id IS NOT NULL))`

## tables

ข้อมูลโต๊ะจริง ไม่ใช่รอบบิล

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('tables_id_seq'::regclass)` | PK | รหัสแถวที่ระบบกำหนด |
| table_no | character varying(10) | ไม่ | `—` | UQ | เลขโต๊ะที่คนอ่าน เช่น T02 |
| seats | smallint | ไม่ | `4` | — | จำนวนที่นั่งของโต๊ะ |
| is_active | boolean | ไม่ | `true` | — | เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก |

Constraints:

- `tables_pkey` — `PRIMARY KEY (id)`
- `tables_seats_check` — `CHECK ((seats > 0))`
- `tables_table_no_key` — `UNIQUE (table_no)`

Indexes:

- `CREATE UNIQUE INDEX tables_pkey ON public.tables USING btree (id)`
- `CREATE UNIQUE INDEX tables_table_no_key ON public.tables USING btree (table_no)`

## users

บัญชีพนักงาน บทบาท และสถานะใช้งาน

| Column | Type | NULL? | Default | Keys | ความหมาย |
|---|---|---|---|---|---|
| id | integer | ไม่ | `nextval('users_id_seq'::regclass)` | PK | รหัสแถวที่ระบบกำหนด |
| username | character varying(50) | ไม่ | `—` | UQ | ชื่อบัญชีเข้าสู่ระบบ ไม่ซ้ำ |
| password_hash | character varying(255) | ไม่ | `—` | — | รหัสผ่าน bcrypt hash; ไม่ส่งออก API |
| full_name | character varying(100) | ไม่ | `—` | — | ชื่อแสดงของพนักงาน |
| role | user_role | ไม่ | `—` | — | บทบาท front_staff/kitchen/owner |
| is_active | boolean | ไม่ | `true` | — | เปิดใช้งาน/เปิดแสดง; ใช้ soft delete สำหรับข้อมูลหลัก |
| created_at | timestamp with time zone | ไม่ | `now()` | — | เวลาสร้างแถว |

Constraints:

- `users_pkey` — `PRIMARY KEY (id)`
- `users_username_key` — `UNIQUE (username)`

Indexes:

- `CREATE UNIQUE INDEX users_pkey ON public.users USING btree (id)`
- `CREATE UNIQUE INDEX users_username_key ON public.users USING btree (username)`

## Views และ Trigger

### v_order_item_amounts

```sql
SELECT oi.id AS order_item_id,
    o.session_id,
    oi.menu_item_id,
    oi.item_name,
    oi.quantity,
    oi.status,
    oi.created_at,
    ((oi.unit_price + COALESCE(opt.extra_sum, (0)::numeric)) * (oi.quantity)::numeric) AS line_total
   FROM ((order_items oi
     JOIN orders o ON ((o.id = oi.order_id)))
     LEFT JOIN LATERAL ( SELECT sum(oio.extra_price) AS extra_sum
           FROM order_item_options oio
          WHERE (oio.order_item_id = oi.id)) opt ON (true));
```

### v_session_totals

```sql
SELECT s.id AS session_id,
    (COALESCE(sum(v.line_total) FILTER (WHERE (v.status <> 'cancelled'::item_status)), (0)::numeric))::numeric(10,2) AS total_amount
   FROM (table_sessions s
     LEFT JOIN v_order_item_amounts v ON ((v.session_id = s.id)))
  GROUP BY s.id;
```

- `CREATE TRIGGER trg_item_status_transition BEFORE UPDATE OF status ON public.order_items FOR EACH ROW EXECUTE FUNCTION check_item_status_transition()`

Transition trigger อนุญาต pending→cooking→ready→served และ pending→cancelled; owner override ใช้ SET LOCAL app.allow_override พร้อม service บันทึกเหตุผล ไม่ใช่สิทธิ์ของผู้ใช้ DB ทั่วไปที่ควรเปิดให้ client เข้าถึง

## ผลตรวจ 3NF

- 1NF: หนึ่งจาน/กลุ่มตัวเลือก/ตัวเลือก/บันทึกสถานะต่อหนึ่งแถว ไม่เก็บรายชื่อวัตถุดิบแบบ comma-separated ในตารางธุรกิจ; string_agg/json_agg เป็น read projection เท่านั้น
- 2NF: ตารางธุรกิจปัจจุบันมี single-column PK ค่าที่ไม่ใช่ key ขึ้นกับทั้ง key ไม่มี partial dependency ของ composite key
- 3NF: แยกหมวด โต๊ะ ผู้ใช้ เมนู กลุ่มตัวเลือก วัตถุดิบ และค่าใช้จ่ายออกจาก transaction ไม่คัดลอกชื่อพนักงาน/หมวดลงทุกออเดอร์
- Snapshot ไม่ใช่การ cache master: item_name/unit_price และ option_name/extra_price หมายถึงข้อตกลง ณ เวลาสั่ง จึงไม่ถูกกำหนดโดย menu_item_id/option_id ปัจจุบันเพียงอย่างเดียว ประวัติต้องไม่ถูก update ตาม master
- line_total/session total คำนวณผ่าน views ไม่เขียนยอดสะสมซ้ำที่ต้อง sync; receipt.total_amount คือเอกสารออกแล้ว เก็บเพื่อยืนยัน ณ เวลาออก
- payments UNIQUE(session_id) และ receipts UNIQUE(session_id) เป็น cardinality ของรุ่นเดิม ไม่รองรับ partial payment; แบบใหม่ต้องเปลี่ยนเป็น bill 1:N payments ตาม TARGET_DESIGN
- `app_settings.value` เป็น key/value ที่ API รู้ชนิด มี validation ใน SettingsIn; ไม่ใช้ตารางนี้เก็บรายการธุรกิจหลายค่า
- schema นี้ผ่านการทบทวนเชิงโครงสร้างโดยผู้ช่วย ยังรอทีมยืนยัน functional dependencies/ความหมายธุรกิจตาม REVIEW.md
