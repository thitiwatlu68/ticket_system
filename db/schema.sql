-- =====================================================================
-- Krua Non Order System - schema.sql (v0.1)
-- ยึดตาม CONTRACT.md ข้อ D1-D7
--   D1 สถานะอยู่ที่ order_items   D2 ออเดอร์ผูกกับ table_sessions
--   D3 สถานะปิดบิลอยู่ที่ session  D4 เงิน NUMERIC(10,2) + snapshot ราคา
--   D5 เวลาเก็บเป็น TIMESTAMPTZ   D6 สั่งกลับบ้าน = session ชนิด takeaway
-- =====================================================================

-- ---------- ENUM ----------
CREATE TYPE user_role        AS ENUM ('front_staff', 'kitchen', 'owner');
CREATE TYPE session_type     AS ENUM ('dine_in', 'takeaway');
CREATE TYPE session_status   AS ENUM ('open', 'bill_requested', 'closed');
CREATE TYPE item_status      AS ENUM ('pending', 'cooking', 'ready', 'served', 'cancelled');
CREATE TYPE availability     AS ENUM ('available', 'sold_out');
CREATE TYPE payment_method   AS ENUM ('cash', 'qr');

-- ---------- ผู้ใช้ (พนักงาน/แม่ครัว/เจ้าของ; ลูกค้าไม่ต้องมีบัญชี ใช้ qr_token) ----------
CREATE TABLE users (
    id             SERIAL PRIMARY KEY,
    username       VARCHAR(50)  NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,
    full_name      VARCHAR(100) NOT NULL,
    role           user_role    NOT NULL,
    is_active      BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ---------- โต๊ะ ----------
CREATE TABLE tables (
    id         SERIAL PRIMARY KEY,
    table_no   VARCHAR(10) NOT NULL UNIQUE,
    seats      SMALLINT    NOT NULL DEFAULT 4 CHECK (seats > 0),
    is_active  BOOLEAN     NOT NULL DEFAULT TRUE
);

-- ---------- รอบบิล (Open Bill) ----------
CREATE TABLE table_sessions (
    id                 SERIAL PRIMARY KEY,
    table_id           INTEGER REFERENCES tables(id),
    type               session_type   NOT NULL DEFAULT 'dine_in',
    qr_token           VARCHAR(64)    NOT NULL UNIQUE,
    status             session_status NOT NULL DEFAULT 'open',
    opened_by          INTEGER REFERENCES users(id),
    opened_at          TIMESTAMPTZ    NOT NULL DEFAULT now(),
    bill_requested_at  TIMESTAMPTZ,
    closed_by          INTEGER REFERENCES users(id),
    closed_at          TIMESTAMPTZ,
    -- นั่งกินที่ร้านต้องมีโต๊ะ / สั่งกลับบ้านไม่มีโต๊ะ
    CONSTRAINT chk_session_table CHECK (
        (type = 'dine_in'  AND table_id IS NOT NULL) OR
        (type = 'takeaway' AND table_id IS NULL)
    ),
    CONSTRAINT chk_session_closed CHECK (
        (status = 'closed') = (closed_at IS NOT NULL)
    )
);
-- 1 โต๊ะมีรอบที่ยังไม่ปิดได้เพียง 1 รอบ
CREATE UNIQUE INDEX uq_one_active_session_per_table
    ON table_sessions (table_id)
    WHERE status <> 'closed' AND table_id IS NOT NULL;
CREATE INDEX idx_sessions_status ON table_sessions (status);

-- ---------- เมนู ----------
CREATE TABLE categories (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    sort_order  INTEGER      NOT NULL DEFAULT 0,
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE
);

CREATE TABLE menu_items (
    id            SERIAL PRIMARY KEY,
    category_id   INTEGER      NOT NULL REFERENCES categories(id),
    name          VARCHAR(150) NOT NULL,
    price         NUMERIC(10,2) NOT NULL CHECK (price >= 0),
    availability  availability NOT NULL DEFAULT 'available',
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_menu_items_category ON menu_items (category_id);

-- กลุ่มตัวเลือก เช่น "ระดับความเผ็ด", "ท็อปปิ้ง"
CREATE TABLE menu_option_groups (
    id            SERIAL PRIMARY KEY,
    menu_item_id  INTEGER      NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    name          VARCHAR(100) NOT NULL,
    is_required   BOOLEAN      NOT NULL DEFAULT FALSE,
    max_select    SMALLINT     NOT NULL DEFAULT 1 CHECK (max_select >= 1)
);

CREATE TABLE menu_options (
    id           SERIAL PRIMARY KEY,
    group_id     INTEGER      NOT NULL REFERENCES menu_option_groups(id) ON DELETE CASCADE,
    name         VARCHAR(100) NOT NULL,
    extra_price  NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (extra_price >= 0),
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE
);

-- ---------- ออเดอร์ (ครั้งที่กดส่ง) ----------
CREATE TABLE orders (
    id          SERIAL PRIMARY KEY,
    session_id  INTEGER     NOT NULL REFERENCES table_sessions(id),
    placed_by   INTEGER     REFERENCES users(id),   -- NULL = ลูกค้าสั่งเอง
    note        TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_orders_session ON orders (session_id);

-- ---------- รายการอาหาร (สถานะอยู่ที่นี่) ----------
CREATE TABLE order_items (
    id             SERIAL PRIMARY KEY,
    order_id       INTEGER      NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    menu_item_id   INTEGER      REFERENCES menu_items(id),
    item_name      VARCHAR(150) NOT NULL,                    -- snapshot ชื่อ ณ ตอนสั่ง
    unit_price     NUMERIC(10,2) NOT NULL CHECK (unit_price >= 0),  -- snapshot ราคา
    quantity       SMALLINT     NOT NULL CHECK (quantity > 0),
    note           TEXT,
    status         item_status  NOT NULL DEFAULT 'pending',
    claimed_by     INTEGER REFERENCES users(id),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    cooking_at     TIMESTAMPTZ,
    ready_at       TIMESTAMPTZ,
    served_at      TIMESTAMPTZ,
    cancelled_at   TIMESTAMPTZ,
    cancelled_by   INTEGER REFERENCES users(id),             -- NULL = ลูกค้ายกเลิกเอง
    cancel_reason  TEXT,
    -- ยกเลิกต้องมีเวลาและเหตุผล
    CONSTRAINT chk_cancel_fields CHECK (
        status <> 'cancelled' OR (cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL)
    )
);
CREATE INDEX idx_items_status_created ON order_items (status, created_at);
CREATE INDEX idx_items_order ON order_items (order_id);

-- ตัวเลือกที่ลูกค้าเลือก (snapshot)
CREATE TABLE order_item_options (
    id             SERIAL PRIMARY KEY,
    order_item_id  INTEGER      NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
    option_id      INTEGER      REFERENCES menu_options(id),
    option_name    VARCHAR(100) NOT NULL,
    extra_price    NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (extra_price >= 0)
);
CREATE INDEX idx_item_options_item ON order_item_options (order_item_id);

-- ประวัติการเปลี่ยนสถานะ (ใช้ตรวจย้อนหลัง)
CREATE TABLE order_status_logs (
    id             SERIAL PRIMARY KEY,
    order_item_id  INTEGER     NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
    from_status    item_status,
    to_status      item_status NOT NULL,
    changed_by     INTEGER REFERENCES users(id),
    reason         TEXT,
    changed_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_status_logs_item ON order_status_logs (order_item_id);

-- ---------- การชำระเงินและใบเสร็จ (1 session : 1 การชำระ) ----------
CREATE TABLE payments (
    id           SERIAL PRIMARY KEY,
    session_id   INTEGER        NOT NULL UNIQUE REFERENCES table_sessions(id),
    method       payment_method NOT NULL,
    amount       NUMERIC(10,2)  NOT NULL CHECK (amount >= 0),
    received_by  INTEGER REFERENCES users(id),
    paid_at      TIMESTAMPTZ    NOT NULL DEFAULT now()
);
CREATE INDEX idx_payments_paid_at ON payments (paid_at);

CREATE TABLE receipts (
    id            SERIAL PRIMARY KEY,
    session_id    INTEGER       NOT NULL UNIQUE REFERENCES table_sessions(id),
    receipt_no    VARCHAR(30)   NOT NULL UNIQUE,
    total_amount  NUMERIC(10,2) NOT NULL CHECK (total_amount >= 0),
    issued_at     TIMESTAMPTZ   NOT NULL DEFAULT now()
);

-- =====================================================================
-- Trigger: กันเปลี่ยนสถานะผิดลำดับในระดับฐานข้อมูล
--   อนุญาต: pending->cooking->ready->served และ pending->cancelled
--   เจ้าของร้านแก้ย้อนหลังได้โดย API ตั้งค่า
--     SET LOCAL app.allow_override = 'on';   ก่อน UPDATE (ต้องบันทึกเหตุผลใน order_status_logs)
-- =====================================================================
CREATE OR REPLACE FUNCTION check_item_status_transition() RETURNS trigger AS $$
BEGIN
    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF current_setting('app.allow_override', true) = 'on' THEN
        RETURN NEW;
    END IF;
    IF (OLD.status = 'pending' AND NEW.status IN ('cooking', 'cancelled'))
       OR (OLD.status = 'cooking' AND NEW.status = 'ready')
       OR (OLD.status = 'ready'   AND NEW.status = 'served') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'INVALID_TRANSITION: % -> %', OLD.status, NEW.status
        USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_item_status_transition
    BEFORE UPDATE OF status ON order_items
    FOR EACH ROW EXECUTE FUNCTION check_item_status_transition();

-- =====================================================================
-- View: ยอดเงินรายการ / ยอดสะสมของบิล (ไม่นับรายการที่ยกเลิก)
--   ใช้ร่วมกันทั้ง API เช็กบิลและรายงาน เพื่อให้ตัวเลขตรงกันทุกที่
-- =====================================================================
CREATE OR REPLACE VIEW v_order_item_amounts AS
SELECT
    oi.id            AS order_item_id,
    o.session_id     AS session_id,
    oi.menu_item_id  AS menu_item_id,
    oi.item_name     AS item_name,
    oi.quantity      AS quantity,
    oi.status        AS status,
    oi.created_at    AS created_at,
    (oi.unit_price + COALESCE(opt.extra_sum, 0)) * oi.quantity AS line_total
FROM order_items oi
JOIN orders o ON o.id = oi.order_id
LEFT JOIN LATERAL (
    SELECT SUM(extra_price) AS extra_sum
    FROM order_item_options oio
    WHERE oio.order_item_id = oi.id
) opt ON TRUE;

CREATE OR REPLACE VIEW v_session_totals AS
SELECT
    s.id AS session_id,
    COALESCE(SUM(v.line_total) FILTER (WHERE v.status <> 'cancelled'), 0)::NUMERIC(10,2) AS total_amount
FROM table_sessions s
LEFT JOIN v_order_item_amounts v ON v.session_id = s.id
GROUP BY s.id;


-- =====================================================================
-- ส่วนเพิ่ม v2: สมาชิก/แต้มสะสม (PDPA), ค่าใช้จ่าย, วัตถุดิบ, ตั้งค่า, log เมนูหมด
-- (ตรงกับข้อ 4.1 และรายงาน 4.2 ของข้อเสนอโครงงาน)
-- =====================================================================
CREATE TYPE stock_status AS ENUM ('available', 'low', 'out');

-- ตั้งค่าที่เจ้าของร้านปรับได้ (เช่น เวลาแจ้งเตือนรายการที่รอนาน ค่าเริ่มต้น 20 นาที)
CREATE TABLE app_settings (
    key          VARCHAR(50)  PRIMARY KEY,
    value        VARCHAR(200) NOT NULL,
    description  TEXT
);
INSERT INTO app_settings (key, value, description) VALUES
    ('kitchen_alert_minutes', '20', 'แจ้งเตือนรายการที่รอเกินกี่นาที'),
    ('baht_per_point',        '25', 'ยอดซื้อกี่บาทต่อ 1 แต้มสะสม')
ON CONFLICT (key) DO NOTHING;

-- สมาชิกแต้มสะสม: เก็บเบอร์โทรเฉพาะเมื่อลูกค้ากดยินยอม PDPA (pdpa_consent_at ห้ามว่าง)
CREATE TABLE members (
    id               SERIAL PRIMARY KEY,
    phone            VARCHAR(15) NOT NULL UNIQUE,
    display_name     VARCHAR(100),
    points           INTEGER     NOT NULL DEFAULT 0 CHECK (points >= 0),
    pdpa_consent_at  TIMESTAMPTZ NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE table_sessions ADD COLUMN member_id INTEGER REFERENCES members(id);

CREATE TABLE point_logs (
    id          SERIAL PRIMARY KEY,
    member_id   INTEGER     NOT NULL REFERENCES members(id),
    session_id  INTEGER     REFERENCES table_sessions(id),
    points      INTEGER     NOT NULL,
    reason      VARCHAR(100) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ค่าใช้จ่ายรายวันแบบภาพรวม (หมวดหมู่เพิ่มเองได้)
CREATE TABLE expense_categories (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL UNIQUE,
    is_active  BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE expenses (
    id            SERIAL PRIMARY KEY,
    expense_date  DATE          NOT NULL,
    category_id   INTEGER       NOT NULL REFERENCES expense_categories(id),
    amount        NUMERIC(10,2) NOT NULL CHECK (amount > 0),
    note          TEXT,
    created_by    INTEGER REFERENCES users(id),
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX idx_expenses_date ON expenses (expense_date);

-- วัตถุดิบ (เก็บเฉพาะสถานะ ไม่คิดต้นทุนรายเมนู ตามขอบเขตข้อ 4.4)
CREATE TABLE ingredient_categories (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE ingredients (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    category_id INTEGER REFERENCES ingredient_categories(id),
    unit        VARCHAR(20)  NOT NULL DEFAULT 'หน่วย',
    status      stock_status NOT NULL DEFAULT 'available',
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
    updated_by  INTEGER REFERENCES users(id),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

ALTER TABLE menu_options ADD COLUMN ingredient_id INTEGER REFERENCES ingredients(id);
CREATE INDEX idx_ingredients_category ON ingredients(category_id);

-- ประวัติการเปิด/ปิดเมนู (ใช้นับความถี่ "ของหมด" ในรายงานที่ 3)
CREATE TABLE availability_logs (
    id            SERIAL PRIMARY KEY,
    menu_item_id  INTEGER      NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    status        availability NOT NULL,
    changed_by    INTEGER REFERENCES users(id),
    changed_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_avail_logs ON availability_logs (menu_item_id, changed_at);

CREATE INDEX idx_orders_created ON orders (created_at);
CREATE INDEX idx_items_created ON order_items (created_at);
