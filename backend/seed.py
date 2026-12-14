#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
seed.py - ใส่ข้อมูลตัวอย่างลงฐานข้อมูล Krua Non Order System

สร้างผู้ใช้ โต๊ะ 13 ตัว เมนู และ "ประวัติออเดอร์ย้อนหลัง" ที่หนาแน่นช่วง 11-14 น.
และ 17-20 น. (ตามข้อ 2.1 ของข้อเสนอ) เพื่อให้รายงาน/Dashboard มีข้อมูลโชว์

วิธีใช้ (รันที่รากโปรเจกต์ หลัง docker compose up -d):
    docker compose exec backend python seed.py --reset         ล้างข้อมูลเดิมแล้วใส่ใหม่
    docker compose exec backend python seed.py --days 14       ประวัติย้อนหลัง 14 วัน (ค่าเริ่มต้น 28)
    docker compose exec backend python seed.py --no-history    ใส่เฉพาะผู้ใช้/โต๊ะ/เมนู (ไม่มีออเดอร์)
(หรือกดปุ่ม "รีเซ็ตข้อมูลเดโม" ในหน้าเจ้าของร้าน)

เมนูและราคาแก้ได้ที่ backend/menu_data.py
บัญชีตัวอย่าง (รหัสผ่านทุกบัญชี demo1234 - ใช้ตอนพัฒนาเท่านั้น):
    owner, front1, front2, kitchen1, kitchen2
"""
import argparse
import os
import random
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
import psycopg
from psycopg.conninfo import make_conninfo

from menu_data import CATEGORIES, OPTION_GROUPS
from app.ingredient_catalog import seed_ingredient_categories

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TZ = timezone(timedelta(hours=7))  # Asia/Bangkok (ไทยไม่มี DST)
DEMO_PASSWORD = "demo1234"
ROOT = Path(__file__).resolve().parent.parent  # รากโปรเจกต์ (ที่มีไฟล์ .env)

ALL_TABLES = [
    "point_logs", "availability_logs", "expenses", "expense_categories", "ingredients", "ingredient_categories",
    "order_status_logs", "order_item_options", "order_items", "orders",
    "payments", "receipts", "table_sessions", "menu_options",
    "menu_option_groups", "menu_items", "categories", "tables", "members", "users",
]
EXPENSE_CATEGORIES = ["วัตถุดิบ", "ค่าแรง", "ค่าแก๊ส/น้ำ/ไฟ", "อื่นๆ"]
INGREDIENTS = [("หมูสับ", "กก."), ("ไก่", "กก."), ("หมูกรอบ", "กก."), ("กุ้ง", "กก."), ("ไข่ไก่", "แผง"),
               ("ข้าวสาร", "กระสอบ"), ("ใบกะเพรา", "กำ"), ("พริก", "กก."), ("น้ำมันพืช", "ขวด"),
               ("น้ำดื่ม", "แพ็ก"), ("ผักกวางตุ้ง", "กก."), ("ก๋วยเตี๋ยว/เส้น", "กก.")]
MEMBERS = [("0811111111", "คุณสมชาย"), ("0822222222", "คุณสมหญิง"), ("0833333333", "คุณนนท์"),
           ("0844444444", None), ("0855555555", "คุณฝน")]

# สัดส่วนบิลตามชั่วโมงของวัน (หนาแน่น 11-14 และ 17-20 ตามข้อมูลสัมภาษณ์)
HOUR_WEIGHTS = {8: 2, 9: 3, 10: 4, 11: 12, 12: 18, 13: 12, 14: 5, 15: 3,
                16: 4, 17: 12, 18: 16, 19: 13, 20: 6, 21: 2}
PEAK_HOURS = {11, 12, 13, 18, 19}

# น้ำหนักตัวเลือกในกลุ่มที่บังคับเลือก 1 ข้อ
CHOICE_WEIGHTS = {"ไม่เผ็ด": 10, "เผ็ดน้อย": 30, "เผ็ดกลาง": 40, "เผ็ดมาก": 20,
                  "หวานปกติ": 60, "หวานน้อย": 30, "ไม่หวาน": 10}
# ความน่าจะเป็นที่แต่ละตัวเลือกเสริมจะถูกเลือก
OPTIONAL_PROB = {"ไม่ใส่ผัก": 0.10, "ไม่ใส่ผงชูรส": 0.05, "เพิ่มไข่ดาว": 0.25,
                 "เพิ่มไข่เจียว": 0.05, "พิเศษ": 0.12}
ITEM_NOTES = ["ขอพริกน้ำปลาเพิ่ม", "ไม่ใส่หอมใหญ่", "ใส่ผักน้อย", "ไข่ดาวไม่สุก"]
CANCEL_REASONS = ["ลูกค้าสั่งผิด", "ลูกค้าเปลี่ยนใจ", "สั่งซ้ำ"]


# ---------------------------------------------------------------- การเชื่อมต่อ
def load_env():
    env = {}
    path = ROOT / ".env"
    if path.exists():
        # utf-8-sig เผื่อไฟล์ที่ PowerShell สร้างมี BOM
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def get_conninfo():
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    env = load_env()
    return make_conninfo(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        user=os.environ.get("POSTGRES_USER") or env.get("POSTGRES_USER", "smartorder"),
        password=os.environ.get("POSTGRES_PASSWORD") or env.get("POSTGRES_PASSWORD", "change_me"),
        dbname=os.environ.get("POSTGRES_DB") or env.get("POSTGRES_DB", "smartorder"),
    )


def connect(retries=30):
    info = get_conninfo()
    last = None
    for _ in range(retries):
        try:
            return psycopg.connect(info)
        except psycopg.OperationalError as exc:
            last = exc
            time.sleep(1)
    raise SystemExit(
        "เชื่อมต่อฐานข้อมูลไม่ได้: %s\n"
        "ตรวจว่า Docker รันอยู่ (docker compose ps) และรหัสผ่านในไฟล์ .env ถูกต้อง" % last
    )


def ensure_schema(cur, tries=15):
    """รอให้ schema.sql ถูกรันเสร็จ (ตอนสร้างฐานข้อมูลใหม่ Docker ใช้เวลาไม่กี่วินาที)"""
    for _ in range(tries):
        cur.execute("SELECT to_regclass('public.users'), to_regclass('public.v_session_totals')")
        users_tbl, view = cur.fetchone()
        if users_tbl is not None and view is not None:
            return
        time.sleep(2)
    raise SystemExit(
        "ยังไม่พบตารางในฐานข้อมูล (schema.sql ยังไม่ถูกรัน)\n"
        "แก้โดยรัน: docker compose down -v ; docker compose up -d"
    )


# ---------------------------------------------------------------- ตัวช่วยสุ่ม
def wchoice(rng, pairs):
    """สุ่ม 1 ค่าตามน้ำหนัก; pairs = [(ค่า, น้ำหนัก), ...]"""
    total = sum(w for _, w in pairs)
    r = rng.uniform(0, total)
    acc = 0
    for value, weight in pairs:
        acc += weight
        if r <= acc:
            return value
    return pairs[-1][0]


def wsample(rng, pairs, k):
    """สุ่ม k ค่าไม่ซ้ำตามน้ำหนัก"""
    pool = list(pairs)
    out = []
    for _ in range(min(k, len(pool))):
        value = wchoice(rng, pool)
        out.append(value)
        pool = [p for p in pool if p[0] is not value]
    return out


# ---------------------------------------------------------------- ข้อมูลอ้างอิง
def seed_reference(cur):
    pw = bcrypt.hashpw(DEMO_PASSWORD.encode(), bcrypt.gensalt(rounds=10)).decode()
    users = [
        ("owner", "เจ้าของร้าน (ตัวอย่าง)", "owner"),
        ("front1", "พนักงานหน้าร้าน 1", "front_staff"),
        ("front2", "พนักงานหน้าร้าน 2", "front_staff"),
        ("kitchen1", "แม่ครัว 1", "kitchen"),
        ("kitchen2", "แม่ครัว 2", "kitchen"),
    ]
    ctx = {"owner": None, "front": [], "kitchen": [], "tables": [], "menu": []}
    for username, full_name, role in users:
        cur.execute(
            "INSERT INTO users (username, password_hash, full_name, role) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (username, pw, full_name, role),
        )
        uid = cur.fetchone()[0]
        if role == "owner":
            ctx["owner"] = uid
        elif role == "front_staff":
            ctx["front"].append(uid)
        else:
            ctx["kitchen"].append(uid)

    for i in range(1, 14):  # 13 โต๊ะ ตามข้อมูลร้านครัวนนท์
        seats = 2 if i <= 3 else (6 if i >= 12 else 4)
        cur.execute(
            "INSERT INTO tables (table_no, seats) VALUES (%s, %s) RETURNING id",
            ("T%02d" % i, seats),
        )
        ctx["tables"].append(cur.fetchone()[0])

    for sort_order, (cat_name, items) in enumerate(CATEGORIES, start=1):
        cur.execute(
            "INSERT INTO categories (name, sort_order) VALUES (%s, %s) RETURNING id",
            (cat_name, sort_order),
        )
        cat_id = cur.fetchone()[0]
        for name, price, weight, group_keys in items:
            cur.execute(
                "INSERT INTO menu_items (category_id, name, price) VALUES (%s, %s, %s) RETURNING id",
                (cat_id, name, price),
            )
            item = {"id": cur.fetchone()[0], "name": name, "price": price,
                    "weight": weight, "groups": []}
            for key in group_keys:
                g_name, required, max_sel, options = OPTION_GROUPS[key]
                cur.execute(
                    "INSERT INTO menu_option_groups (menu_item_id, name, is_required, max_select) "
                    "VALUES (%s, %s, %s, %s) RETURNING id",
                    (item["id"], g_name, required, max_sel),
                )
                group = {"id": cur.fetchone()[0], "required": required,
                         "max": max_sel, "options": []}
                for o_name, extra in options:
                    cur.execute(
                        "INSERT INTO menu_options (group_id, name, extra_price) "
                        "VALUES (%s, %s, %s) RETURNING id",
                        (group["id"], o_name, extra),
                    )
                    group["options"].append(
                        {"id": cur.fetchone()[0], "name": o_name, "extra": extra})
                item["groups"].append(group)
            ctx["menu"].append(item)

    for name in EXPENSE_CATEGORIES:
        cur.execute("INSERT INTO expense_categories (name) VALUES (%s) ON CONFLICT (name) DO NOTHING", (name,))
    cur.execute("SELECT id, name FROM expense_categories")
    ctx["exp_cat"] = {r[1]: r[0] for r in cur.fetchall()}
    for name, unit in INGREDIENTS:
        cur.execute("INSERT INTO ingredients (name, unit, updated_by) VALUES (%s,%s,%s)",
                    (name, unit, ctx["owner"]))
    # Explicit links keep ingredient switches and order validation consistent.
    for label, _ in OPTION_GROUPS["protein"][3]:
        cur.execute("INSERT INTO ingredients(name,unit) VALUES (%s,'รายการ') ON CONFLICT(name) DO NOTHING", (label,))
    cur.execute("""UPDATE menu_options o SET ingredient_id=i.id FROM menu_option_groups g, ingredients i
                   WHERE o.group_id=g.id AND g.name='เลือกวัตถุดิบ' AND o.name=i.name""")
    cur.execute("UPDATE ingredients SET status='low' WHERE name='ไข่ไก่'")
    seed_ingredient_categories(cur)
    ctx["members"] = []
    for phone, name in MEMBERS:
        cur.execute("INSERT INTO members (phone, display_name, pdpa_consent_at) VALUES (%s,%s,now()) RETURNING id",
                    (phone, name))
        ctx["members"].append(cur.fetchone()[0])
    cur.execute("""INSERT INTO app_settings (key, value, description) VALUES
        ('kitchen_alert_minutes','20','แจ้งเตือนรายการที่รอเกินกี่นาที'),
        ('baht_per_point','25','ยอดซื้อกี่บาทต่อ 1 แต้มสะสม')
        ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value""")
    return ctx


# ---------------------------------------------------------------- ประวัติออเดอร์
def pick_options(rng, item):
    chosen = []
    for group in item["groups"]:
        opts = group["options"]
        if group["required"]:
            chosen.append(wchoice(rng, [(o, CHOICE_WEIGHTS.get(o["name"], 1)) for o in opts]))
        else:
            picked = [o for o in opts if rng.random() < OPTIONAL_PROB.get(o["name"], 0.1)]
            chosen.extend(picked[: group["max"]])
    return chosen


def mins(rng, lo, hi):
    return timedelta(minutes=rng.randint(lo, hi), seconds=rng.randint(0, 59))


def build_items(rng, ctx, created, placed_by_staff):
    """สร้างรายการอาหารของ 1 ออเดอร์ พร้อมเวลาแต่ละสถานะ"""
    peak = created.hour in PEAK_HOURS
    n_items = wchoice(rng, [(1, 30), (2, 40), (3, 22), (4, 8)])
    picked = wsample(rng, [(m, m["weight"]) for m in ctx["menu"]], n_items)
    items = []
    for menu in picked:
        options = pick_options(rng, menu)
        qty = 2 if rng.random() < 0.15 else 1
        cooking_at = created + mins(rng, 1, 4 + (6 if peak else 0))
        ready_at = cooking_at + mins(rng, 3, 8 + (5 if peak else 0))
        served_at = ready_at + mins(rng, 1, 4)
        items.append({
            "menu": menu,
            "qty": qty,
            "options": options,
            "note": rng.choice(ITEM_NOTES) if rng.random() < 0.06 else None,
            "status": "served",
            "created": created,
            "cooking_at": cooking_at,
            "ready_at": ready_at,
            "served_at": served_at,
            "claimed_by": rng.choice(ctx["kitchen"]),
            "served_by": rng.choice(ctx["front"]),
            "cancelled_at": None,
            "cancelled_by": None,
            "cancel_reason": None,
            "line_total": (menu["price"] + sum(o["extra"] for o in options)) * qty,
        })
    return items


def make_bill(cur, rng, ctx, opened_at, table_id, receipt_seq):
    """สร้าง 1 บิล (1 session ที่ปิดแล้ว) พร้อมออเดอร์ รายการ ตัวเลือก log การชำระเงิน ใบเสร็จ"""
    is_dine = table_id is not None
    n_orders = 2 if (is_dine and rng.random() < 0.20) else 1
    opener = rng.choice(ctx["front"])

    orders = []
    for k in range(n_orders):
        if k == 0:
            created = opened_at + (mins(rng, 2, 6) if is_dine else mins(rng, 0, 1))
        else:
            created = orders[-1]["created"] + mins(rng, 8, 20)
        placed_by = rng.choice(ctx["front"]) if (not is_dine or rng.random() < 0.25) else None
        items = build_items(rng, ctx, created, placed_by)
        orders.append({"created": created, "placed_by": placed_by, "items": items})

    # ยกเลิกบางรายการ (~3%) ต้องเหลืออย่างน้อย 1 รายการที่ไม่ถูกยกเลิก
    all_items = [it for o in orders for it in o["items"]]
    for it in all_items:
        if rng.random() < 0.03:
            it.update(status="cancelled", cooking_at=None, ready_at=None, served_at=None,
                      claimed_by=None, served_by=None,
                      cancelled_at=it["created"] + timedelta(seconds=rng.randint(30, 180)),
                      cancelled_by=rng.choice([None, rng.choice(ctx["front"])]),
                      cancel_reason=rng.choice(CANCEL_REASONS))
    if all(it["status"] == "cancelled" for it in all_items):
        keep = all_items[0]
        keep.update(status="served", cancelled_at=None, cancelled_by=None, cancel_reason=None,
                    claimed_by=rng.choice(ctx["kitchen"]), served_by=rng.choice(ctx["front"]),
                    cooking_at=keep["created"] + mins(rng, 1, 4),
                    )
        keep["ready_at"] = keep["cooking_at"] + mins(rng, 3, 8)
        keep["served_at"] = keep["ready_at"] + mins(rng, 1, 4)

    live = [it for it in all_items if it["status"] != "cancelled"]
    last_served = max(it["served_at"] for it in live)
    if is_dine:
        bill_requested_at = last_served + mins(rng, 10, 35)
        closed_at = bill_requested_at + mins(rng, 1, 4)
    else:
        bill_requested_at = None
        closed_at = last_served + mins(rng, 1, 3)
    cashier = rng.choice(ctx["front"])
    total = sum(it["line_total"] for it in live)
    member_id = rng.choice(ctx["members"]) if rng.random() < 0.12 else None  # ~12% ของบิลสะสมแต้ม

    cur.execute(
        "INSERT INTO table_sessions (table_id, type, qr_token, status, opened_by, opened_at, "
        "bill_requested_at, closed_by, closed_at, member_id) "
        "VALUES (%s, %s, %s, 'closed', %s, %s, %s, %s, %s, %s) RETURNING id",
        (table_id, "dine_in" if is_dine else "takeaway", uuid.uuid4().hex,
         opener, opened_at, bill_requested_at, cashier, closed_at, member_id),
    )
    session_id = cur.fetchone()[0]

    for order in orders:
        cur.execute(
            "INSERT INTO orders (session_id, placed_by, created_at) VALUES (%s, %s, %s) RETURNING id",
            (session_id, order["placed_by"], order["created"]),
        )
        order_id = cur.fetchone()[0]
        for it in order["items"]:
            m = it["menu"]
            cur.execute(
                "INSERT INTO order_items (order_id, menu_item_id, item_name, unit_price, quantity, "
                "note, status, claimed_by, created_at, cooking_at, ready_at, served_at, "
                "cancelled_at, cancelled_by, cancel_reason) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (order_id, m["id"], m["name"], m["price"], it["qty"], it["note"], it["status"],
                 it["claimed_by"], it["created"], it["cooking_at"], it["ready_at"],
                 it["served_at"], it["cancelled_at"], it["cancelled_by"], it["cancel_reason"]),
            )
            item_id = cur.fetchone()[0]
            for opt in it["options"]:
                cur.execute(
                    "INSERT INTO order_item_options (order_item_id, option_id, option_name, extra_price) "
                    "VALUES (%s, %s, %s, %s)",
                    (item_id, opt["id"], opt["name"], opt["extra"]),
                )
            logs = [(None, "pending", order["placed_by"], None, it["created"])]
            if it["status"] == "cancelled":
                logs.append(("pending", "cancelled", it["cancelled_by"],
                             it["cancel_reason"], it["cancelled_at"]))
            else:
                logs += [
                    ("pending", "cooking", it["claimed_by"], None, it["cooking_at"]),
                    ("cooking", "ready", it["claimed_by"], None, it["ready_at"]),
                    ("ready", "served", it["served_by"], None, it["served_at"]),
                ]
            for from_s, to_s, by, reason, at in logs:
                cur.execute(
                    "INSERT INTO order_status_logs (order_item_id, from_status, to_status, "
                    "changed_by, reason, changed_at) VALUES (%s, %s, %s, %s, %s, %s)",
                    (item_id, from_s, to_s, by, reason, at),
                )

    method = "cash" if rng.random() < 0.6 else "qr"
    cur.execute(
        "INSERT INTO payments (session_id, method, amount, received_by, paid_at) "
        "VALUES (%s, %s, %s, %s, %s)",
        (session_id, method, total, cashier, closed_at),
    )
    day_key = closed_at.astimezone(TZ).strftime("%Y%m%d")
    receipt_seq[day_key] += 1
    cur.execute(
        "INSERT INTO receipts (session_id, receipt_no, total_amount, issued_at) "
        "VALUES (%s, %s, %s, %s)",
        (session_id, "R%s-%04d" % (day_key, receipt_seq[day_key]), total, closed_at),
    )
    if member_id:
        pts = int(total // 25)
        if pts > 0:
            cur.execute("UPDATE members SET points=points+%s WHERE id=%s", (pts, member_id))
            cur.execute("INSERT INTO point_logs (member_id, session_id, points, reason, created_at) "
                        "VALUES (%s,%s,%s,%s,%s)",
                        (member_id, session_id, pts, "ได้แต้มจากบิล R%s-%04d" % (day_key, receipt_seq[day_key]),
                         closed_at))
    return closed_at, total


def seed_history(cur, rng, ctx, days):
    today = datetime.now(TZ).date()
    receipt_seq = defaultdict(int)
    hours = list(HOUR_WEIGHTS.keys())
    weights = [HOUR_WEIGHTS[h] for h in hours]
    min_dt = datetime.min.replace(tzinfo=TZ)
    n_bills = 0
    for back in range(days, 0, -1):
        day_revenue = 0
        day = today - timedelta(days=back)
        weekend = day.weekday() >= 5
        count = rng.randint(40, 70) if weekend else rng.randint(60, 100)
        times = []
        for _ in range(count):
            hour = rng.choices(hours, weights)[0]
            times.append(datetime(day.year, day.month, day.day, hour,
                                  rng.randint(0, 59), rng.randint(0, 59), tzinfo=TZ))
        times.sort()
        busy_until = {}
        for opened_at in times:
            free = [t for t in ctx["tables"] if busy_until.get(t, min_dt) <= opened_at]
            table_id = None
            if free and rng.random() >= 0.20:  # ~20% สั่งกลับบ้าน หรือโต๊ะเต็มก็เป็นกลับบ้าน
                table_id = rng.choice(free)
            closed_at, total = make_bill(cur, rng, ctx, opened_at, table_id, receipt_seq)
            day_revenue += float(total)
            if table_id is not None:
                busy_until[table_id] = closed_at
            n_bills += 1
        seed_day_extras(cur, rng, ctx, day, day_revenue)
    return n_bills


def seed_day_extras(cur, rng, ctx, day, day_revenue):
    """ค่าใช้จ่ายรายวันแบบภาพรวม + เหตุการณ์เมนูหมด (ใช้ในรายงานที่ 1 และ 3)"""
    cat = ctx["exp_cat"]
    rows = [("วัตถุดิบ", round(day_revenue * rng.uniform(0.30, 0.38), 0)),
            ("ค่าแรง", 1200 if day.weekday() < 5 else 900),
            ("ค่าแก๊ส/น้ำ/ไฟ", rng.randint(150, 260))]
    if rng.random() < 0.15:
        rows.append(("อื่นๆ", rng.randint(50, 300)))
    for name, amount in rows:
        cur.execute("INSERT INTO expenses (expense_date, category_id, amount, created_by) VALUES (%s,%s,%s,%s)",
                    (day, cat[name], amount, ctx["owner"]))
    # เมนูยอดนิยมหมดบ่อยกว่าเมนูอื่น (น้ำหนักตามความนิยม)
    for _ in range(rng.choice([0, 0, 1, 1, 2])):
        menu = wchoice(rng, [(m, m["weight"]) for m in ctx["menu"]])
        start = datetime(day.year, day.month, day.day, rng.choice([11, 12, 13, 18, 19]),
                         rng.randint(0, 59), tzinfo=TZ)
        cook = rng.choice(ctx["kitchen"])
        cur.execute("INSERT INTO availability_logs (menu_item_id, status, changed_by, changed_at) "
                    "VALUES (%s,'sold_out',%s,%s)", (menu["id"], cook, start))
        cur.execute("INSERT INTO availability_logs (menu_item_id, status, changed_by, changed_at) "
                    "VALUES (%s,'available',%s,%s)", (menu["id"], cook, start + timedelta(minutes=rng.randint(20, 90))))


# ---------------------------------------------------------------- ตรวจผล
def verify(conn):
    cur = conn.cursor()
    q = lambda sql: (cur.execute(sql), cur.fetchall())[1]
    print("\n=== สรุปข้อมูลที่ใส่ ===")
    for tbl in ["users", "tables", "categories", "menu_items", "menu_options",
                "table_sessions", "orders", "order_items", "order_status_logs",
                "payments", "receipts", "members", "expenses", "ingredients", "availability_logs"]:
        print("  %-20s %7d แถว" % (tbl, q("SELECT COUNT(*) FROM %s" % tbl)[0][0]))
    cancelled = q("SELECT COUNT(*) FROM order_items WHERE status='cancelled'")[0][0]
    print("  (รายการที่ยกเลิก: %d)" % cancelled)

    print("\n=== ตรวจความถูกต้อง ===")
    bad = q("SELECT COUNT(*) FROM payments p JOIN v_session_totals v USING (session_id) "
            "WHERE p.amount <> v.total_amount")[0][0]
    print("  ยอด payments ไม่ตรงกับ view v_session_totals: %d บิล  %s" % (bad, "OK" if bad == 0 else "ผิดพลาด!"))
    bad2 = q("SELECT COUNT(*) FROM receipts r JOIN payments p USING (session_id) "
             "WHERE r.total_amount <> p.amount")[0][0]
    print("  ใบเสร็จไม่ตรงกับ payments: %d ใบ  %s" % (bad2, "OK" if bad2 == 0 else "ผิดพลาด!"))
    if bad or bad2:
        raise SystemExit(1)

    print("\n=== ตัวอย่างรายงาน (ใช้ SQL แบบเดียวกับที่ Dashboard จะใช้) ===")
    print("  เมนูขายดี 5 อันดับ (จำนวนจาน):")
    for name, qty in q("SELECT item_name, SUM(quantity) FROM v_order_item_amounts "
                       "WHERE status <> 'cancelled' GROUP BY item_name "
                       "ORDER BY SUM(quantity) DESC LIMIT 5"):
        print("    %-24s %6d" % (name, qty))
    print("  ช่วงเวลาที่รายการเข้าครัวมากสุด 5 ชั่วโมง:")
    for hour, cnt in q("SELECT EXTRACT(HOUR FROM created_at AT TIME ZONE 'Asia/Bangkok')::int AS h, COUNT(*) "
                       "FROM order_items GROUP BY h ORDER BY COUNT(*) DESC LIMIT 5"):
        print("    %02d:00-%02d:59  %6d รายการ" % (hour, hour, cnt))
    rows = q("SELECT COUNT(DISTINCT s.id), COALESCE(SUM(p.amount),0), "
             "COALESCE(AVG(p.amount),0)::numeric(10,2) "
             "FROM table_sessions s JOIN payments p ON p.session_id = s.id")
    bills, revenue, avg = rows[0]
    print("  รวม %d บิล ยอดขาย %s บาท เฉลี่ย %s บาท/บิล" % (bills, revenue, avg))
    exp_total = q("SELECT COALESCE(SUM(amount),0) FROM expenses")[0][0]
    print("  ค่าใช้จ่ายรวม %s บาท  กำไรเบื้องต้น %s บาท" % (exp_total, revenue - exp_total))


def load(conn, days=28, rng_seed=2026, reset=False, history=True):
    """ใส่ข้อมูลทั้งหมดใน transaction เดียว: ถ้าพลาดกลางทางจะไม่เหลือข้อมูลครึ่งๆ กลางๆ"""
    rng = random.Random(rng_seed)
    with conn.cursor() as cur:
        ensure_schema(cur)
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] > 0:
            if not reset:
                raise SystemExit("ฐานข้อมูลมีข้อมูลอยู่แล้ว ใช้ --reset เพื่อล้างแล้วใส่ใหม่")
            cur.execute("TRUNCATE %s RESTART IDENTITY CASCADE" % ", ".join(ALL_TABLES))
            print("ล้างข้อมูลเดิมแล้ว")
        ctx = seed_reference(cur)
        print("ใส่ผู้ใช้ โต๊ะ และเมนูแล้ว (%d เมนู)" % len(ctx["menu"]))
        n = 0
        if history:
            n = seed_history(cur, rng, ctx, days)
            print("สร้างบิลย้อนหลัง %d บิล (%d วัน)" % (n, days))
    conn.commit()
    return n


def reseed(dsn, days=28):
    """เรียกจากหน้าเจ้าของร้าน (ปุ่มรีเซ็ตเดโม): คืนจำนวนแถวหลักๆ"""
    with psycopg.connect(dsn) as conn:
        n = load(conn, days=days, reset=True, history=days > 0)
        cur = conn.cursor()
        cur.execute("ANALYZE")
        conn.commit()
        cur.execute("SELECT (SELECT COUNT(*) FROM users), (SELECT COUNT(*) FROM menu_items), "
                    "(SELECT COUNT(*) FROM order_items)")
        u, m, oi = cur.fetchone()
    return {"bills": n, "users": u, "menu_items": m, "order_items": oi, "days": days}


def main():
    parser = argparse.ArgumentParser(description="ใส่ข้อมูลตัวอย่างลงฐานข้อมูล Krua Non")
    parser.add_argument("--days", type=int, default=28, help="จำนวนวันย้อนหลัง (ค่าเริ่มต้น 28)")
    parser.add_argument("--seed", type=int, default=2026, help="ค่าเริ่มต้นตัวสุ่ม (ค่าเดิม = ข้อมูลเดิม)")
    parser.add_argument("--reset", action="store_true", help="ล้างข้อมูลเดิมก่อนใส่")
    parser.add_argument("--no-history", action="store_true", help="ไม่สร้างประวัติออเดอร์")
    args = parser.parse_args()

    conn = connect()
    try:
        load(conn, args.days, args.seed, args.reset, not args.no_history)
        conn.autocommit = True
        conn.execute("ANALYZE")  # ให้ Adminer แสดงจำนวนแถวถูกต้อง
        verify(conn)
    finally:
        conn.close()
    print("\nเสร็จแล้ว  บัญชีตัวอย่าง: owner / front1 / front2 / kitchen1 / kitchen2  รหัสผ่าน: %s" % DEMO_PASSWORD)


if __name__ == "__main__":
    main()
