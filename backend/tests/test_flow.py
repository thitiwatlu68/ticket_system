"""ชุดทดสอบระบบ Smart Order (Test Cases ตามตัวชี้วัดข้อ 4.3: ความถูกต้อง 100% / เรียลไทม์ 1-3 วินาที / ความเสถียร)

รัน (ระบบต้องเปิดอยู่):  docker compose exec backend python -m pytest tests -v
ตัวแปร BASE_URL ใช้ชี้เซิร์ฟเวอร์ (ค่าเริ่มต้น http://localhost:8000)
หมายเหตุ: ชุดทดสอบสร้างบิลจริงของ "วันนี้" ในฐานข้อมูล ก่อนเดโมให้กดรีเซ็ตข้อมูลเดโมในหน้าเจ้าของร้าน"""
import json
import os
import re
import time

import httpx
import psycopg
import pytest
from websockets.sync.client import connect as ws_connect

BASE = os.environ.get("BASE_URL", "http://localhost:8000")
WS = BASE.replace("http", "ws", 1)
DSN = os.environ.get("DATABASE_URL") or "host={h} port=5432 user={u} password={p} dbname={d}".format(
    h=os.environ.get("DB_HOST", "db"), u=os.environ.get("POSTGRES_USER", "smartorder"),
    p=os.environ.get("POSTGRES_PASSWORD", "change_me"), d=os.environ.get("POSTGRES_DB", "smartorder"))
A = BASE + "/api/v1"


def login(user, pw="demo1234"):
    r = httpx.post(A + "/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="module")
def front():
    return login("front1")


@pytest.fixture(scope="module")
def kitchen():
    return login("kitchen1")


@pytest.fixture(scope="module")
def owner():
    return login("owner")


@pytest.fixture(scope="module")
def menu():
    return httpx.get(A + "/menu").json()


def find_item(menu, name):
    for c in menu["categories"]:
        for i in c["items"]:
            if i["name"] == name:
                return i
    raise AssertionError("ไม่พบเมนู " + name)


def free_table(front):
    t = httpx.get(A + "/tables", headers=front).json()
    free = [x for x in t if not x["session_id"]]
    assert free, "ไม่มีโต๊ะว่าง (ปิดบิลที่ค้างก่อนทดสอบ)"
    return free[0]


def open_table(front):
    t = free_table(front)
    s = httpx.post(A + "/tables/%d/sessions" % t["id"], headers=front).json()
    return s["id"], {"X-Session-Token": httpx.get(A + "/sessions/%d/link" % s["id"], headers=front).json()["url"].split("t=")[1]}, t


def opts(item, *names):
    out = []
    if any(g["name"] == "เลือกวัตถุดิบ" for g in item["option_groups"]):
        names = (*names, "หมูสับ")
    for g in item["option_groups"]:
        for o in g["options"]:
            if o["name"] in names:
                out.append(o["id"])
    return out


def run_item_to_ready(item_id, kitchen):
    assert httpx.post(A + "/order-items/%d/claim" % item_id, headers=kitchen).status_code == 200
    assert httpx.patch(A + "/order-items/%d/status" % item_id, headers=kitchen, json={"status": "ready"}).status_code == 200


# ---------------------------------------------------------------- สิทธิ์ผู้ใช้ (RBAC)
class TestAuth:
    def test_login_ok_and_bad(self):
        assert httpx.post(A + "/auth/login", json={"username": "owner", "password": "x"}).status_code == 401
        assert httpx.post(A + "/auth/login", json={"username": "nope", "password": "demo1234"}).json()["code"] == "BAD_CREDENTIALS"
        assert login("owner")

    def test_roles_enforced(self, front, kitchen, owner):
        assert httpx.get(A + "/kitchen/queue", headers=kitchen).status_code == 200
        assert httpx.get(A + "/admin/users", headers=front).status_code == 403          # หน้าร้านเข้าหลังบ้านเจ้าของไม่ได้
        assert httpx.get(A + "/reports/sales-summary", headers=kitchen).status_code == 403
        assert httpx.post(A + "/tables/1/sessions", headers=kitchen).status_code == 403   # ครัวเปิดโต๊ะไม่ได้
        assert httpx.get(A + "/tables").status_code == 401                                # ไม่ล็อกอิน
        assert httpx.get(A + "/admin/users", headers=owner).status_code == 200

    def test_customer_token_scope(self, front):
        assert httpx.get(A + "/sessions/current", headers={"X-Session-Token": "zzz"}).json()["code"] == "BAD_SESSION_TOKEN"
        assert httpx.get(A + "/kitchen/queue", headers={"X-Session-Token": "zzz"}).status_code == 401


# ---------------------------------------------------------------- ความถูกต้องของยอดเงิน (100% Accuracy)
class TestAccuracy:
    def test_totals_with_options_and_quantity(self, front, kitchen, menu):
        sid, ct, _ = open_table(front)
        kp = find_item(menu, "กะเพรา")             # ฐาน 45 + วัตถุดิบและตัวเลือก
        extra_egg = opts(kp, "เพิ่มไข่ดาว")              # +10
        spicy = opts(kp, "เผ็ดกลาง")                      # +0 (บังคับเลือก)
        special = opts(kp, "พิเศษ")                       # +10
        water = find_item(menu, "น้ำเปล่า")
        r = httpx.post(A + "/orders", headers=ct, json={"items": [
            {"menu_item_id": kp["id"], "quantity": 2, "option_ids": list(set(spicy + extra_egg + special))},   # (45+15+10+10)*2 = 160
            {"menu_item_id": water["id"], "quantity": 3, "option_ids": opts(water, "หวานปกติ") if water["option_groups"] else []},
        ]})
        assert r.status_code == 201, r.text
        expected = (kp["price"] + 15 + 10 + 10) * 2 + water["price"] * 3
        cur = httpx.get(A + "/sessions/current", headers=ct).json()
        assert cur["total_amount"] == pytest.approx(expected)
        # ราคา ณ ตอนสั่งต้องไม่เปลี่ยนแม้เจ้าของปรับราคาเมนูทีหลัง (snapshot)
        owner = login("owner")
        httpx.put(A + "/admin/menu-items/%d" % kp["id"], headers=owner, json={"price": kp["price"] + 100})
        try:
            assert httpx.get(A + "/sessions/current", headers=ct).json()["total_amount"] == pytest.approx(expected)
        finally:
            httpx.put(A + "/admin/menu-items/%d" % kp["id"], headers=owner, json={"price": kp["price"]})
        # ยกเลิกรายการ pending แล้วยอดต้องลด
        item = cur["items"][1]
        assert httpx.post(A + "/order-items/%d/cancel" % item["id"], headers=ct, json={}).status_code == 200
        after = httpx.get(A + "/sessions/current", headers=ct).json()["total_amount"]
        assert after == pytest.approx(expected - water["price"] * 3)
        # เก็บกวาด: ทำรายการที่เหลือให้เสร็จ แล้วชำระ
        left = [i for i in httpx.get(A + "/sessions/current", headers=ct).json()["items"] if i["status"] == "pending"]
        for i in left:
            run_item_to_ready(i["id"], kitchen)
        r = httpx.post(A + "/sessions/%d/pay" % sid, headers=front, json={"method": "cash"})
        assert r.status_code == 200 and r.json()["total_amount"] == pytest.approx(after)

    def test_payment_equals_view_for_all_history(self):
        with psycopg.connect(DSN) as c:
            bad = c.execute("SELECT COUNT(*) FROM payments p JOIN v_session_totals v USING (session_id) WHERE p.amount<>v.total_amount").fetchone()[0]
            bad2 = c.execute("SELECT COUNT(*) FROM receipts r JOIN payments p USING (session_id) WHERE r.total_amount<>p.amount").fetchone()[0]
        assert bad == 0 and bad2 == 0


# ---------------------------------------------------------------- กฎการตรวจสอบข้อมูล (Validation)
class TestValidation:
    def test_required_and_max_options(self, front, menu):
        sid, ct, _ = open_table(front)
        kp = find_item(menu, "กะเพรา")
        miss = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": kp["id"], "quantity": 1, "option_ids": []}]})
        assert miss.status_code == 400 and miss.json()["code"] == "OPTION_REQUIRED"          # ไม่เลือกระดับเผ็ด
        two_spice = opts(kp, "เผ็ดน้อย", "เผ็ดกลาง")
        r = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": kp["id"], "quantity": 1, "option_ids": two_spice}]})
        assert r.status_code == 400 and r.json()["code"] == "BAD_OPTION"                      # เลือกเกิน 1 ข้อ
        assert httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": kp["id"], "quantity": 0, "option_ids": []}]}).status_code == 400
        assert httpx.post(A + "/orders", headers=ct, json={"items": []}).status_code == 400
        # ตัวเลือกของเมนูอื่น
        other = find_item(menu, "น้ำเปล่า")
        bad = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": other["id"], "quantity": 1, "option_ids": opts(kp, "เผ็ดกลาง")}]})
        assert bad.json()["code"] == "BAD_OPTION"
        # ไม่มีอะไรถูกบันทึกจากคำขอที่ผิด
        assert httpx.get(A + "/sessions/current", headers=ct).json()["items"] == []
        httpx.post(A + "/sessions/%d/close-empty" % sid, headers=front)

    def test_sold_out_blocks_order_and_logs(self, front, kitchen, menu):
        sid, ct, _ = open_table(front)
        it = find_item(menu, "น้ำเปล่า")
        assert httpx.patch(A + "/menu-items/%d/availability" % it["id"], headers=kitchen, json={"availability": "sold_out"}).status_code == 200
        try:
            r = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": it["id"], "quantity": 1, "option_ids": []}]})
            assert r.status_code == 409 and r.json()["code"] == "SOLD_OUT"
        finally:
            httpx.patch(A + "/menu-items/%d/availability" % it["id"], headers=kitchen, json={"availability": "available"})
        with psycopg.connect(DSN) as c:
            n = c.execute("SELECT COUNT(*) FROM availability_logs WHERE menu_item_id=%s AND status='sold_out' AND changed_at > now() - interval '1 minute'", (it["id"],)).fetchone()[0]
        assert n >= 1
        httpx.post(A + "/sessions/%d/close-empty" % sid, headers=front)

    def test_status_order_and_cancel_rules(self, front, kitchen, menu):
        sid, ct, _ = open_table(front)
        it = find_item(menu, "น้ำเปล่า")
        oid = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": it["id"], "quantity": 1, "option_ids": opts(it, "หวานปกติ")}]}).json()["items"][0]["order_item_id"]
        # ข้ามขั้น pending -> ready ไม่ได้
        r = httpx.patch(A + "/order-items/%d/status" % oid, headers=kitchen, json={"status": "ready"})
        assert r.status_code == 409 and r.json()["code"] == "INVALID_TRANSITION"
        # หน้าร้านกด served ตอนยัง pending ไม่ได้
        assert httpx.patch(A + "/order-items/%d/status" % oid, headers=front, json={"status": "served"}).status_code == 409
        assert httpx.post(A + "/order-items/%d/claim" % oid, headers=kitchen).status_code == 200
        # เริ่มทำแล้วยกเลิกไม่ได้ (ทั้งลูกค้าและพนักงาน)
        assert httpx.post(A + "/order-items/%d/cancel" % oid, headers=ct, json={}).json()["code"] == "NOT_CANCELLABLE"
        assert httpx.post(A + "/order-items/%d/cancel" % oid, headers=front, json={"reason": "ลองยกเลิก"}).status_code == 409
        # ปิดบิลขณะกำลังทำไม่ได้
        assert httpx.post(A + "/sessions/%d/pay" % sid, headers=front, json={"method": "cash"}).json()["code"] == "ITEMS_IN_PROGRESS"
        httpx.patch(A + "/order-items/%d/status" % oid, headers=kitchen, json={"status": "ready"})
        assert httpx.patch(A + "/order-items/%d/status" % oid, headers=front, json={"status": "served"}).status_code == 200
        assert httpx.post(A + "/sessions/%d/pay" % sid, headers=front, json={"method": "qr"}).status_code == 200

    def test_cancel_logs_who_and_why(self, front, menu):
        sid, ct, _ = open_table(front)
        it = find_item(menu, "น้ำเปล่า")
        oid = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": it["id"], "quantity": 1, "option_ids": opts(it, "หวานปกติ")}]}).json()["items"][0]["order_item_id"]
        assert httpx.post(A + "/order-items/%d/cancel" % oid, headers=front, json={}).json()["code"] == "REASON_REQUIRED"   # พนักงานต้องใส่เหตุผล
        assert httpx.post(A + "/order-items/%d/cancel" % oid, headers=front, json={"reason": "ลูกค้าเปลี่ยนใจ"}).status_code == 200
        with psycopg.connect(DSN) as c:
            row = c.execute("SELECT cancelled_by, cancel_reason FROM order_items WHERE id=%s", (oid,)).fetchone()
            log = c.execute("SELECT to_status, changed_by, reason FROM order_status_logs WHERE order_item_id=%s ORDER BY id DESC LIMIT 1", (oid,)).fetchone()
        assert row[0] is not None and row[1] == "ลูกค้าเปลี่ยนใจ"
        assert log[0] == "cancelled" and log[2] == "ลูกค้าเปลี่ยนใจ"
        httpx.post(A + "/sessions/%d/close-empty" % sid, headers=front)

    def test_one_open_bill_per_table(self, front):
        t = free_table(front)
        s = httpx.post(A + "/tables/%d/sessions" % t["id"], headers=front)
        assert s.status_code == 201
        assert httpx.post(A + "/tables/%d/sessions" % t["id"], headers=front).json()["code"] == "TABLE_BUSY"
        httpx.post(A + "/sessions/%d/close-empty" % s.json()["id"], headers=front)


# ---------------------------------------------------------------- วงจรเต็ม + เรียลไทม์ + ใบเสร็จ + แต้ม
class TestEndToEnd:
    def test_full_flow_with_realtime_and_points(self, front, kitchen, menu):
        sid, ct, t = open_table(front)
        token = ct["X-Session-Token"]
        kp = find_item(menu, "กะเพรา")
        with ws_connect(WS + "/ws?channel=kitchen&token=" + kitchen["Authorization"][7:]) as kws, \
             ws_connect("%s/ws?channel=session:%d&token=%s" % (WS, sid, token)) as cws, \
             ws_connect(WS + "/ws?channel=front&token=" + front["Authorization"][7:]) as fws:
            t0 = time.time()
            r = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": kp["id"], "quantity": 2, "option_ids": opts(kp, "เผ็ดกลาง", "เพิ่มไข่ดาว")}], "note": "ขอเร็วๆ"})
            assert r.status_code == 201
            ev = json.loads(kws.recv(timeout=3))
            lat = time.time() - t0
            assert ev["event"] == "order.created" and lat < 1.0, "ครัวต้องเห็นออเดอร์ใน 1 วินาที (จริง %.3f)" % lat
            assert json.loads(fws.recv(timeout=3))["event"] == "order.created"
            iid = r.json()["items"][0]["order_item_id"]
            # FIFO: ออเดอร์ที่เข้าก่อนอยู่หน้าคิว
            q = httpx.get(A + "/kitchen/queue", headers=kitchen).json()["items"]
            times = [x["created_at"] for x in q]
            assert times == sorted(times)
            mine = next(x for x in q if x["id"] == iid)
            assert "เพิ่มไข่ดาว" in mine["options"] and mine["table_no"] == t["table_no"]
            httpx.post(A + "/order-items/%d/claim" % iid, headers=kitchen)
            assert json.loads(cws.recv(timeout=3))["event"] == "order.created"          # ลูกค้าได้รับ order.created ก่อน
            ev = json.loads(cws.recv(timeout=3))
            assert ev["event"] == "item.status_changed" and ev["data"]["status"] == "cooking"
            httpx.patch(A + "/order-items/%d/status" % iid, headers=kitchen, json={"status": "ready"})
            assert json.loads(cws.recv(timeout=3))["data"]["status"] == "ready"
            assert httpx.patch(A + "/order-items/%d/status" % iid, headers=front, json={"status": "served"}).status_code == 200
            # สมาชิกต้องยินยอม PDPA
            m = httpx.post(A + "/sessions/current/member", headers=ct, json={"phone": "0899999999", "consent": False})
            assert m.status_code == 400 and m.json()["code"] == "CONSENT_REQUIRED"
            mem = httpx.post(A + "/sessions/current/member", headers=ct, json={"phone": "089-999-9999", "consent": True}).json()
            assert mem["member_phone"] == "089-xxx-9999"                                   # เบอร์ถูกปิดบางส่วน
            before = mem["member_points"]
            # เรียกเช็กบิล -> หน้าร้านได้รับแจ้งเตือน
            assert httpx.post(A + "/sessions/current/request-bill", headers=ct).status_code == 200
            while True:
                if json.loads(fws.recv(timeout=3))["event"] == "bill.requested":
                    break
            # หลังเรียกเช็กบิล ลูกค้าสั่งเพิ่มเองไม่ได้
            assert httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": kp["id"], "quantity": 1, "option_ids": opts(kp, "เผ็ดกลาง")}]}).json()["code"] == "BILL_REQUESTED"
            total = httpx.get(A + "/sessions/%d" % sid, headers=front).json()["total_amount"]
            pay = httpx.post(A + "/sessions/%d/pay" % sid, headers=front, json={"method": "qr"}).json()
            assert pay["total_amount"] == pytest.approx(total)
            assert re.fullmatch(r"R\d{8}-\d{4}", pay["receipt_no"])
            assert pay["points_earned"] == int(total // 25)
            seen = set()
            for _ in range(6):
                try:
                    seen.add(json.loads(cws.recv(timeout=1))["event"])
                except Exception:
                    break
            assert "session.closed" in seen
        # หลังปิดบิล: QR เดิมใช้ไม่ได้, ชำระซ้ำไม่ได้, โต๊ะว่างทันที
        assert httpx.get(A + "/sessions/current", headers=ct).status_code == 401
        assert httpx.post(A + "/sessions/%d/pay" % sid, headers=front, json={"method": "cash"}).json()["code"] == "ALREADY_PAID"
        tbl = next(x for x in httpx.get(A + "/tables", headers=front).json() if x["id"] == t["id"])
        assert tbl["session_id"] is None
        rc = httpx.get(A + "/sessions/%d/receipt" % sid, headers=front).json()
        assert rc["receipt_no"] == pay["receipt_no"] and rc["items"][0]["quantity"] == 2
        with psycopg.connect(DSN) as c:
            pts = c.execute("SELECT points FROM members WHERE phone='0899999999'").fetchone()[0]
        assert pts == before + pay["points_earned"]

    def test_takeaway_in_same_kitchen_queue(self, front, kitchen, menu):
        s = httpx.post(A + "/sessions/takeaway", headers=front).json()
        it = find_item(menu, "น้ำเปล่า")
        r = httpx.post(A + "/orders", headers=front, json={"session_id": s["id"], "items": [{"menu_item_id": it["id"], "quantity": 1, "option_ids": opts(it, "หวานปกติ")}]})
        assert r.status_code == 201
        q = httpx.get(A + "/kitchen/queue", headers=kitchen).json()["items"]
        mine = next(x for x in q if x["id"] == r.json()["items"][0]["order_item_id"])
        assert mine["type"] == "takeaway" and mine["table_no"] is None
        run_item_to_ready(mine["id"], kitchen)
        assert httpx.post(A + "/sessions/%d/pay" % s["id"], headers=front, json={"method": "cash"}).status_code == 200   # ready อัตโนมัติเป็น served

    def test_overdue_flag_follows_setting(self, front, kitchen, owner, menu):
        sid, ct, _ = open_table(front)
        it = find_item(menu, "น้ำเปล่า")
        iid = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": it["id"], "quantity": 1, "option_ids": opts(it, "หวานปกติ")}]}).json()["items"][0]["order_item_id"]
        with psycopg.connect(DSN) as c:
            c.execute("UPDATE order_items SET created_at = now() - interval '25 minutes' WHERE id=%s", (iid,))
            c.commit()
        q = httpx.get(A + "/kitchen/queue", headers=kitchen).json()
        assert next(x for x in q["items"] if x["id"] == iid)["overdue"] is True and q["alert_minutes"] == 20
        httpx.put(A + "/admin/settings", headers=owner, json={"kitchen_alert_minutes": 30})
        try:
            assert next(x for x in httpx.get(A + "/kitchen/queue", headers=kitchen).json()["items"] if x["id"] == iid)["overdue"] is False
        finally:
            httpx.put(A + "/admin/settings", headers=owner, json={"kitchen_alert_minutes": 20})
        httpx.post(A + "/order-items/%d/cancel" % iid, headers=front, json={"reason": "ทดสอบ"})
        httpx.post(A + "/sessions/%d/close-empty" % sid, headers=front)


# ---------------------------------------------------------------- รายงาน 4 แบบ ต้องตรงกับข้อมูลจริง
class TestReports:
    RANGE = "?from=2020-01-01&to=2099-12-31"

    def test_sales_summary_matches_sql(self, owner):
        r = httpx.get(A + "/reports/sales-summary?from=2026-01-01&to=2099-12-31", headers=owner).json()
        with psycopg.connect(DSN) as c:
            bills, rev = c.execute("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM payments").fetchone()
            exp = c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses").fetchone()[0]
        assert r["totals"]["bills"] == bills
        assert r["totals"]["revenue"] == pytest.approx(float(rev))
        assert r["totals"]["expenses"] == pytest.approx(float(exp))
        assert r["totals"]["profit"] == pytest.approx(float(rev - exp))
        assert r["totals"]["avg_per_bill"] == pytest.approx(round(float(rev) / bills, 2))

    def test_top_menus_matches_sql(self, owner):
        r = httpx.get(A + "/reports/top-menus?from=2026-01-01&to=2099-12-31", headers=owner).json()["items"]
        with psycopg.connect(DSN) as c:
            tot = c.execute("SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(line_total),0) FROM v_order_item_amounts WHERE status<>'cancelled'").fetchone()
        assert sum(i["qty"] for i in r) == tot[0]
        assert sum(i["revenue"] for i in r) == pytest.approx(float(tot[1]))
        assert [i["qty"] for i in r] == sorted([i["qty"] for i in r], reverse=True)
        assert r[0]["rank_qty"] == 1

    def test_peak_hours_matches_sql(self, owner):
        r = httpx.get(A + "/reports/peak-hours?from=2026-01-01&to=2099-12-31", headers=owner).json()
        with psycopg.connect(DSN) as c:
            n = c.execute("SELECT COUNT(*) FROM order_items").fetchone()[0]
        assert sum(h["items"] for h in r["hours"]) == n and len(r["hours"]) == 24
        top = max(r["hours"], key=lambda h: h["items"])
        assert top["level"] == "peak" and 11 <= top["hour"] <= 20   # สอดคล้องช่วงหนาแน่นในข้อ 2.1

    def test_trends_sma(self, owner):
        today = httpx.get(A + "/reports/today", headers=owner).json()["date"]
        r = httpx.get(A + "/reports/trends?from=2026-01-01&to=" + today, headers=owner).json()
        s = r["series"][0]["points"]
        for i in (len(s) - 1, len(s) // 2, 3):   # SMA = ค่าเฉลี่ยของ 7 วันล่าสุด (วันแรกๆ ใช้เท่าที่มี)
            window = [p["qty"] for p in s[max(0, i - 6): i + 1]]
            assert s[i]["sma7"] == pytest.approx(sum(window) / len(window), abs=0.01)
        assert isinstance(r["stockouts"], list)


# ---------------------------------------------------------------- เจ้าของร้าน: จัดการข้อมูล
class TestOwnerAdmin:
    def test_user_crud(self, owner):
        u = httpx.post(A + "/admin/users", headers=owner, json={"username": "tmp_user", "password": "secret1", "full_name": "ทดสอบ", "role": "kitchen"})
        if u.status_code == 409:
            uid = next(x["id"] for x in httpx.get(A + "/admin/users?q=tmp_user", headers=owner).json())
            httpx.put(A + "/admin/users/%d" % uid, headers=owner, json={"is_active": True, "password": "secret1", "role": "kitchen"})  # เคยทดสอบแล้ว
        else:
            assert u.status_code == 201
            uid = u.json()["id"]
        assert login("tmp_user", "secret1")
        assert httpx.put(A + "/admin/users/%d" % uid, headers=owner, json={"role": "front_staff"}).json()["role"] == "front_staff"
        assert httpx.delete(A + "/admin/users/%d" % uid, headers=owner).status_code == 200
        assert httpx.post(A + "/auth/login", json={"username": "tmp_user", "password": "secret1"}).status_code == 401   # บัญชีปิดแล้วเข้าไม่ได้

    def test_menu_table_expense_crud(self, owner):
        cat = httpx.post(A + "/admin/categories", headers=owner, json={"name": "ทดสอบ-%d" % int(time.time())}).json()
        item = httpx.post(A + "/admin/menu-items", headers=owner, json={"category_id": cat["id"], "name": "เมนูทดสอบ", "price": 99}).json()
        g = httpx.post(A + "/admin/menu-items/%d/option-groups" % item["id"], headers=owner, json={"name": "ขนาด", "is_required": True, "max_select": 1, "options": [{"name": "เล็ก", "extra_price": 0}, {"name": "ใหญ่", "extra_price": 20}]}).json()
        m = httpx.get(A + "/menu").json()
        it = find_item(m, "เมนูทดสอบ")
        assert [o["name"] for o in it["option_groups"][0]["options"]] == ["เล็ก", "ใหญ่"]
        assert httpx.delete(A + "/admin/menu-items/%d" % item["id"], headers=owner).status_code == 200
        with pytest.raises(AssertionError):
            find_item(httpx.get(A + "/menu").json(), "เมนูทดสอบ")
        httpx.delete(A + "/admin/categories/%d" % cat["id"], headers=owner)
        tno = "X%d" % (int(time.time()) % 1000)
        t = httpx.post(A + "/admin/tables", headers=owner, json={"table_no": tno, "seats": 2}).json()
        assert httpx.post(A + "/admin/tables", headers=owner, json={"table_no": tno}).json()["code"] == "DUPLICATE"
        assert "svg" in httpx.get(A + "/tables/%d/link" % t["id"], headers=owner).json()["qr_svg"]
        httpx.delete(A + "/admin/tables/%d" % t["id"], headers=owner)
        cats = httpx.get(A + "/admin/expense-categories", headers=owner).json()
        e = httpx.post(A + "/admin/expenses", headers=owner, json={"expense_date": "2026-01-01", "category_id": cats[0]["id"], "amount": 123.45}).json()
        assert httpx.delete(A + "/admin/expenses/%d" % e["id"], headers=owner).status_code == 200

    def test_owner_override_logged(self, front, owner, menu):
        sid, ct, _ = open_table(front)
        it = find_item(menu, "น้ำเปล่า")
        iid = httpx.post(A + "/orders", headers=ct, json={"items": [{"menu_item_id": it["id"], "quantity": 1, "option_ids": opts(it, "หวานปกติ")}]}).json()["items"][0]["order_item_id"]
        assert httpx.post(A + "/admin/order-items/%d/override" % iid, headers=owner, json={"status": "served", "reason": ""}).status_code == 400
        assert httpx.post(A + "/admin/order-items/%d/override" % iid, headers=owner, json={"status": "served", "reason": "ครัวลืมกด"}).status_code == 200
        with psycopg.connect(DSN) as c:
            log = c.execute("SELECT reason FROM order_status_logs WHERE order_item_id=%s ORDER BY id DESC LIMIT 1", (iid,)).fetchone()
        assert "เจ้าของแก้ไข" in log[0]
        assert httpx.post(A + "/sessions/%d/pay" % sid, headers=front, json={"method": "cash"}).status_code == 200
