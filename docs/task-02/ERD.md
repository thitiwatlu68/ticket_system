# ER Diagram — ปัจจุบัน

ความสัมพันธ์จาก FK จริง ดู [Data Dictionary](DATA_DICTIONARY.md) สำหรับทุกคอลัมน์/constraint แยกภาพเพื่ออ่านง่าย ภาพเต็มคือ `erd-current.mmd`

## รอบบิลและรายการอาหาร

```mermaid
erDiagram
  tables {
    integer id PK
    character_varying_10_ table_no UK
    smallint seats
    boolean is_active
  }
  table_sessions {
    integer id FK,FK,FK,PK,FK
    integer table_id FK
    session_type type
    character_varying_64_ qr_token UK
    session_status status
    integer opened_by FK
    timestamp_with_time_zone opened_at
    timestamp_with_time_zone bill_requested_at
    integer closed_by FK
    timestamp_with_time_zone closed_at
    integer member_id FK
  }
  users {
    integer id PK
    character_varying_50_ username UK
    character_varying_255_ password_hash
    character_varying_100_ full_name
    user_role role
    boolean is_active
    timestamp_with_time_zone created_at
  }
  orders {
    integer id PK,FK,FK
    integer session_id FK
    integer placed_by FK
    text note
    timestamp_with_time_zone created_at
  }
  order_items {
    integer id FK,FK,FK,FK,PK
    integer order_id FK
    integer menu_item_id FK
    character_varying_150_ item_name
    numeric_10_2_ unit_price
    smallint quantity
    text note
    item_status status
    integer claimed_by FK
    timestamp_with_time_zone created_at
    timestamp_with_time_zone cooking_at
    timestamp_with_time_zone ready_at
    timestamp_with_time_zone served_at
    timestamp_with_time_zone cancelled_at
    integer cancelled_by FK
    text cancel_reason
  }
  order_item_options {
    integer id FK,FK,PK
    integer order_item_id FK
    integer option_id FK
    character_varying_100_ option_name
    numeric_10_2_ extra_price
  }
  payments {
    integer id PK,FK,FK
    integer session_id FK,UK
    payment_method method
    numeric_10_2_ amount
    integer received_by FK
    timestamp_with_time_zone paid_at
  }
  receipts {
    integer id PK,FK
    integer session_id FK,UK
    character_varying_30_ receipt_no UK
    numeric_10_2_ total_amount
    timestamp_with_time_zone issued_at
  }
  order_items ||--o{ order_item_options : "order_item_id"
  users |o--o{ order_items : "cancelled_by"
  users |o--o{ order_items : "claimed_by"
  orders ||--o{ order_items : "order_id"
  users |o--o{ orders : "placed_by"
  table_sessions ||--o{ orders : "session_id"
  users |o--o{ payments : "received_by"
  table_sessions ||--o| payments : "session_id"
  table_sessions ||--o| receipts : "session_id"
  users |o--o{ table_sessions : "closed_by"
  users |o--o{ table_sessions : "opened_by"
  tables |o--o{ table_sessions : "table_id"
```

## เมนู วัตถุดิบ ประวัติ และหลังร้าน

```mermaid
erDiagram
  users {
    integer id PK
    character_varying_50_ username UK
    character_varying_255_ password_hash
    character_varying_100_ full_name
    user_role role
    boolean is_active
    timestamp_with_time_zone created_at
  }
  categories {
    integer id PK
    character_varying_100_ name UK
    integer sort_order
    boolean is_active
  }
  menu_items {
    integer id FK,PK
    integer category_id FK
    character_varying_150_ name
    numeric_10_2_ price
    availability availability
    boolean is_active
    timestamp_with_time_zone created_at
  }
  menu_option_groups {
    integer id FK,PK
    integer menu_item_id FK
    character_varying_100_ name
    boolean is_required
    smallint max_select
  }
  menu_options {
    integer id FK,FK,PK
    integer group_id FK
    character_varying_100_ name
    numeric_10_2_ extra_price
    boolean is_active
    integer ingredient_id FK
  }
  ingredients {
    integer id PK,FK
    character_varying_100_ name UK
    character_varying_20_ unit
    stock_status status
    boolean is_active
    integer updated_by FK
    timestamp_with_time_zone updated_at
  }
  availability_logs {
    integer id FK,FK,PK
    integer menu_item_id FK
    availability status
    integer changed_by FK
    timestamp_with_time_zone changed_at
  }
  expense_categories {
    integer id PK
    character_varying_100_ name UK
    boolean is_active
  }
  expenses {
    integer id FK,FK,PK
    date expense_date
    integer category_id FK
    numeric_10_2_ amount
    text note
    integer created_by FK
    timestamp_with_time_zone created_at
  }
  order_status_logs {
    integer id FK,FK,PK
    integer order_item_id FK
    item_status from_status
    item_status to_status
    integer changed_by FK
    text reason
    timestamp_with_time_zone changed_at
  }
  order_items {
    integer id FK,FK,FK,FK,PK
    integer order_id FK
    integer menu_item_id FK
    character_varying_150_ item_name
    numeric_10_2_ unit_price
    smallint quantity
    text note
    item_status status
    integer claimed_by FK
    timestamp_with_time_zone created_at
    timestamp_with_time_zone cooking_at
    timestamp_with_time_zone ready_at
    timestamp_with_time_zone served_at
    timestamp_with_time_zone cancelled_at
    integer cancelled_by FK
    text cancel_reason
  }
  users |o--o{ availability_logs : "changed_by"
  menu_items ||--o{ availability_logs : "menu_item_id"
  expense_categories ||--o{ expenses : "category_id"
  users |o--o{ expenses : "created_by"
  users |o--o{ ingredients : "updated_by"
  categories ||--o{ menu_items : "category_id"
  menu_items ||--o{ menu_option_groups : "menu_item_id"
  menu_option_groups ||--o{ menu_options : "group_id"
  ingredients |o--o{ menu_options : "ingredient_id"
  users |o--o{ order_items : "cancelled_by"
  users |o--o{ order_items : "claimed_by"
  menu_items |o--o{ order_items : "menu_item_id"
  users |o--o{ order_status_logs : "changed_by"
  order_items ||--o{ order_status_logs : "order_item_id"
```

`table_sessions.member_id` → `members` และ `point_logs` เป็น legacy; `app_settings` และ `catalog_migrations` เป็น key/value ที่ไม่มี FK ภาพเต็มรวมทั้งหมด

การอ่าน: วงกลมหมายถึง optional และขาอีกาคือหลายแถว; FK NULL แสดงว่า parent เป็น optional. โต๊ะหนึ่งมีหลายรอบย้อนหลัง แต่มีรอบที่ยังไม่ปิดได้เพียงหนึ่งรอบจาก partial unique index
