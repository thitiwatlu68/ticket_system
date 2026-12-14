"""ตรรกะธุรกิจหลัก (ใช้ร่วมกันหลาย router): ดูบิล สั่งอาหาร เปลี่ยนสถานะ ยกเลิก ปิดบิล"""
import datetime
import io
import uuid

import qrcode
import qrcode.image.svg
from psycopg import errors as pgerr

from .db import all_, get_setting, one, tx
from .util import ApiError
from .ws import hub

TZ = datetime.timezone(datetime.timedelta(hours=7))


# ---------------------------------------------------------------- ตัวช่วย
def mask_phone(p):
    return None if not p else p[:3] + "-xxx-" + p[-4:]


def qr_svg(data):
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    s = buf.getvalue().decode()
    return s[s.index("<svg"):]


def table_label(session):
    return session.get("table_no") or "กลับบ้าน"


# ---------------------------------------------------------------- ดูบิล
def session_view(session_id, full=False):
    s = one("""SELECT s.id, s.status, s.type, s.table_id, t.table_no, s.opened_at, s.bill_requested_at,
                      s.member_id, m.phone AS member_phone, m.points AS member_points
               FROM table_sessions s LEFT JOIN tables t ON t.id=s.table_id
               LEFT JOIN members m ON m.id=s.member_id WHERE s.id=%s""", (session_id,))
    if not s:
        raise ApiError(404, "ไม่พบบิล", "NOT_FOUND")
    s["member_phone"] = mask_phone(s["member_phone"])
    s["items"] = all_("""
        SELECT oi.id, oi.menu_item_id, oi.item_name, oi.quantity, oi.status, oi.note, oi.unit_price,
               oi.created_at, oi.cancel_reason, v.line_total,
               COALESCE((SELECT json_agg(json_build_object('name', option_name, 'extra_price', extra_price)
                                         ORDER BY id) FROM order_item_options
                         WHERE order_item_id=oi.id), '[]'::json) AS options
        FROM order_items oi JOIN orders o ON o.id=oi.order_id
        JOIN v_order_item_amounts v ON v.order_item_id=oi.id
        WHERE o.session_id=%s ORDER BY oi.id""", (session_id,))
    s["total_amount"] = one("SELECT total_amount FROM v_session_totals WHERE session_id=%s",
                            (session_id,))["total_amount"]
    s["baht_per_point"] = int(get_setting("baht_per_point", "25"))
    return s


# ---------------------------------------------------------------- สั่งอาหาร
def create_order(session_id, placed_by, items, note, by_customer):
    """บันทึกออเดอร์ 1 ใบ (หลายรายการ) ใน transaction เดียว: ผิดข้อใดข้อหนึ่ง = ไม่บันทึกอะไรเลย"""
    with tx() as cur:
        cur.execute("SELECT s.status, s.type, t.table_no FROM table_sessions s "
                    "LEFT JOIN tables t ON t.id=s.table_id WHERE s.id=%s FOR UPDATE OF s", (session_id,))
        s = cur.fetchone()
        if not s or s["status"] == "closed":
            raise ApiError(409, "บิลนี้ปิดแล้ว", "SESSION_CLOSED")
        if by_customer and s["status"] == "bill_requested":
            raise ApiError(409, "เรียกเช็กบิลแล้ว หากต้องการสั่งเพิ่มโปรดแจ้งพนักงาน", "BILL_REQUESTED")
        cur.execute("INSERT INTO orders (session_id, placed_by, note) VALUES (%s,%s,%s) RETURNING id",
                    (session_id, placed_by, note))
        order_id = cur.fetchone()["id"]
        created = []
        for it in items:
            cur.execute("SELECT name, price, availability FROM menu_items WHERE id=%s AND is_active",
                        (it.menu_item_id,))
            m = cur.fetchone()
            if not m:
                raise ApiError(404, "ไม่พบเมนู id %s" % it.menu_item_id, "NOT_FOUND")
            if m["availability"] != "available":
                raise ApiError(409, "เมนู \"%s\" หมดแล้ว" % m["name"], "SOLD_OUT")
            cur.execute("SELECT id, name, is_required, max_select FROM menu_option_groups WHERE menu_item_id=%s",
                        (it.menu_item_id,))
            groups = {g["id"]: g for g in cur.fetchall()}
            cur.execute("""SELECT o.id, o.group_id, o.name, o.extra_price,
                                  (i.id IS NULL OR (i.is_active AND i.status<>'out')) AS available FROM menu_options o
                           JOIN menu_option_groups g ON g.id=o.group_id
                           LEFT JOIN ingredients i ON i.id=o.ingredient_id
                           WHERE g.menu_item_id=%s AND o.is_active""", (it.menu_item_id,))
            valid = {o["id"]: o for o in cur.fetchall()}
            if len(set(it.option_ids)) != len(it.option_ids):
                raise ApiError(400, "ตัวเลือกซ้ำกัน", "BAD_OPTION")
            counts = {}
            for oid in it.option_ids:
                if oid not in valid:
                    raise ApiError(400, "ตัวเลือกไม่ตรงกับเมนู \"%s\"" % m["name"], "BAD_OPTION")
                if not valid[oid]["available"]:
                    raise ApiError(409, "วัตถุดิบ %s หมดชั่วคราว กรุณาเลือกใหม่" % valid[oid]["name"], "SOLD_OUT")
                counts[valid[oid]["group_id"]] = counts.get(valid[oid]["group_id"], 0) + 1
            for gid, g in groups.items():
                c = counts.get(gid, 0)
                has_active = any(o["group_id"] == gid for o in valid.values())
                if c > g["max_select"]:
                    raise ApiError(400, "\"%s\" เลือกได้ไม่เกิน %d ข้อ" % (g["name"], g["max_select"]), "BAD_OPTION")
                if g["is_required"] and c == 0:
                    raise ApiError(400, "กรุณาเลือก \"%s\" ของ %s" % (g["name"], m["name"]), "OPTION_REQUIRED")
            cur.execute("""INSERT INTO order_items (order_id, menu_item_id, item_name, unit_price, quantity, note)
                           VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (order_id, it.menu_item_id, m["name"], m["price"], it.quantity, it.note))
            item_id = cur.fetchone()["id"]
            for oid in it.option_ids:
                o = valid[oid]
                cur.execute("""INSERT INTO order_item_options (order_item_id, option_id, option_name, extra_price)
                               VALUES (%s,%s,%s,%s)""", (item_id, oid, o["name"], o["extra_price"]))
            cur.execute("""INSERT INTO order_status_logs (order_item_id, from_status, to_status, changed_by)
                           VALUES (%s,NULL,'pending',%s)""", (item_id, placed_by))
            created.append({"order_item_id": item_id, "item_name": m["name"], "quantity": it.quantity})
    res = {"order_id": order_id, "session_id": session_id, "table_no": s["table_no"],
           "type": s["type"], "items": created}
    hub.emit("order.created", res, hub.session_channels(session_id))
    return res


# ---------------------------------------------------------------- สถานะรายการ
def _log(cur, item_id, old, new, by, reason=None):
    cur.execute("""INSERT INTO order_status_logs (order_item_id, from_status, to_status, changed_by, reason)
                   VALUES (%s,%s,%s,%s,%s)""", (item_id, old, new, by, reason))


def change_status(item_id, new_status, user):
    """pending->cooking->ready->served เท่านั้น (ฐานข้อมูลมี trigger กันข้ามขั้นซ้ำอีกชั้น)"""
    try:
        with tx() as cur:
            cur.execute("""SELECT oi.status, o.session_id FROM order_items oi
                           JOIN orders o ON o.id=oi.order_id WHERE oi.id=%s FOR UPDATE OF oi""", (item_id,))
            row = cur.fetchone()
            if not row:
                raise ApiError(404, "ไม่พบรายการ", "NOT_FOUND")
            old = row["status"]
            col = {"cooking": "cooking_at", "ready": "ready_at", "served": "served_at"}[new_status]
            claim = ", claimed_by=%s" if new_status == "cooking" else ""
            cur.execute("UPDATE order_items SET status=%s, " + col + "=now()" + claim + " WHERE id=%s",
                        [new_status] + ([user["id"]] if claim else []) + [item_id])
            _log(cur, item_id, old, new_status, user["id"])
            res = {"order_item_id": item_id, "session_id": row["session_id"], "status": new_status,
                   "by": user["username"]}
    except pgerr.CheckViolation:
        raise ApiError(409, "เปลี่ยนสถานะข้ามขั้นไม่ได้ (ลำดับ: รอทำ > กำลังทำ > เสร็จแล้ว > เสิร์ฟแล้ว)",
                       "INVALID_TRANSITION")
    hub.emit("item.status_changed", res, hub.session_channels(res["session_id"]))
    return res


def cancel_item(item_id, user, session, reason):
    """ยกเลิกได้เฉพาะ pending; ลูกค้า (user=None, session=บิลตัวเอง) หรือพนักงานหน้าร้าน/เจ้าของ"""
    with tx() as cur:
        cur.execute("""SELECT oi.status, o.session_id FROM order_items oi
                       JOIN orders o ON o.id=oi.order_id WHERE oi.id=%s FOR UPDATE OF oi""", (item_id,))
        row = cur.fetchone()
        if not row or (session and row["session_id"] != session["id"]):
            raise ApiError(404, "ไม่พบรายการ", "NOT_FOUND")
        if row["status"] != "pending":
            raise ApiError(409, "ยกเลิกได้เฉพาะรายการที่ \"รอทำ\" เท่านั้น", "NOT_CANCELLABLE")
        by = user["id"] if user else None
        reason = (reason or "").strip() or ("ลูกค้ายกเลิกเอง" if not user else "")
        if len(reason) < 2:
            raise ApiError(400, "ต้องระบุเหตุผลการยกเลิก", "REASON_REQUIRED")
        cur.execute("""UPDATE order_items SET status='cancelled', cancelled_at=now(), cancelled_by=%s,
                       cancel_reason=%s WHERE id=%s""", (by, reason, item_id))
        _log(cur, item_id, "pending", "cancelled", by, reason)
        res = {"order_item_id": item_id, "session_id": row["session_id"], "status": "cancelled",
               "by": user["username"] if user else "customer"}
    hub.emit("item.status_changed", res, hub.session_channels(res["session_id"]))
    return res


def override_status(item_id, new_status, reason, user):
    """เจ้าของแก้สถานะได้ทุกทาง (ข้อ 4.1 เจ้าของร้าน) บันทึก log พร้อมเหตุผลเสมอ"""
    reason = (reason or "").strip()
    if len(reason) < 2:
        raise ApiError(400, "ต้องระบุเหตุผลการแก้สถานะ", "REASON_REQUIRED")
    with tx() as cur:
        cur.execute("""SELECT oi.status, o.session_id FROM order_items oi
                       JOIN orders o ON o.id=oi.order_id WHERE oi.id=%s FOR UPDATE OF oi""", (item_id,))
        row = cur.fetchone()
        if not row:
            raise ApiError(404, "ไม่พบรายการ", "NOT_FOUND")
        cur.execute("SELECT status FROM table_sessions WHERE id=%s", (row["session_id"],))
        if cur.fetchone()["status"] == "closed":
            raise ApiError(409, "บิลปิดแล้ว แก้สถานะไม่ได้", "SESSION_CLOSED")
        old = row["status"]
        cur.execute("SELECT set_config('app.allow_override','on',true)")
        sets = {"pending": "cooking_at=NULL, ready_at=NULL, served_at=NULL, cancelled_at=NULL, cancelled_by=NULL, cancel_reason=NULL, claimed_by=NULL",
                "cooking": "cooking_at=COALESCE(cooking_at,now()), ready_at=NULL, served_at=NULL, cancelled_at=NULL, cancelled_by=NULL, cancel_reason=NULL",
                "ready": "cooking_at=COALESCE(cooking_at,now()), ready_at=COALESCE(ready_at,now()), served_at=NULL, cancelled_at=NULL, cancelled_by=NULL, cancel_reason=NULL",
                "served": "cooking_at=COALESCE(cooking_at,now()), ready_at=COALESCE(ready_at,now()), served_at=COALESCE(served_at,now()), cancelled_at=NULL, cancelled_by=NULL, cancel_reason=NULL",
                "cancelled": "cancelled_at=now(), cancelled_by=%s, cancel_reason=%s"}[new_status]
        args = [new_status] + ([user["id"], reason] if new_status == "cancelled" else []) + [item_id]
        cur.execute("UPDATE order_items SET status=%s, " + sets + " WHERE id=%s", args)
        _log(cur, item_id, old, new_status, user["id"], "[เจ้าของแก้ไข] " + reason)
        res = {"order_item_id": item_id, "session_id": row["session_id"], "status": new_status,
               "by": user["username"]}
    hub.emit("item.status_changed", res, hub.session_channels(res["session_id"]))
    return res


# ---------------------------------------------------------------- บิล / ชำระเงิน
def open_dine_in(table_id, user_id):
    try:
        with tx() as cur:
            cur.execute("SELECT table_no, is_active FROM tables WHERE id=%s", (table_id,))
            t = cur.fetchone()
            if not t or not t["is_active"]:
                raise ApiError(404, "ไม่พบโต๊ะ", "NOT_FOUND")
            cur.execute("""INSERT INTO table_sessions (table_id, type, qr_token, opened_by)
                           VALUES (%s,'dine_in',%s,%s) RETURNING id, status, opened_at""",
                        (table_id, uuid.uuid4().hex, user_id))
            res = cur.fetchone()
            res["table_no"] = t["table_no"]
    except pgerr.UniqueViolation:
        raise ApiError(409, "โต๊ะนี้เปิดบิลอยู่แล้ว", "TABLE_BUSY")
    hub.emit("session.opened", res, ["front"])
    return res


def open_takeaway(user_id):
    res = one("""INSERT INTO table_sessions (table_id, type, qr_token, opened_by)
                 VALUES (NULL,'takeaway',%s,%s) RETURNING id, status, opened_at""",
              (uuid.uuid4().hex, user_id))
    hub.emit("session.opened", res, ["front"])
    return res


def request_bill(session):
    with tx() as cur:
        cur.execute("SELECT status FROM table_sessions WHERE id=%s FOR UPDATE", (session["id"],))
        st = cur.fetchone()["status"]
        if st == "closed":
            raise ApiError(409, "บิลนี้ปิดแล้ว", "SESSION_CLOSED")
        cur.execute("""SELECT COUNT(*) AS n FROM order_items oi JOIN orders o ON o.id=oi.order_id
                       WHERE o.session_id=%s AND oi.status<>'cancelled'""", (session["id"],))
        if cur.fetchone()["n"] == 0:
            raise ApiError(409, "ยังไม่มีรายการอาหารในบิล", "EMPTY_BILL")
        if st == "open":
            cur.execute("UPDATE table_sessions SET status='bill_requested', bill_requested_at=now() WHERE id=%s",
                        (session["id"],))
    v = session_view(session["id"])
    hub.emit("bill.requested", {"session_id": session["id"], "table_no": v["table_no"],
                                "type": v["type"], "total_amount": float(v["total_amount"])},
             hub.session_channels(session["id"]))
    return {"session_id": session["id"], "status": "bill_requested", "total_amount": v["total_amount"]}


def pay(session_id, method, user):
    """รับชำระ: ตรวจ -> บันทึกชำระ -> ออกใบเสร็จ -> ปิดบิล -> เคลียร์โต๊ะ -> ให้แต้ม (transaction เดียว)"""
    with tx() as cur:
        cur.execute("SELECT status, member_id FROM table_sessions WHERE id=%s FOR UPDATE", (session_id,))
        s = cur.fetchone()
        if not s:
            raise ApiError(404, "ไม่พบบิล", "NOT_FOUND")
        if s["status"] == "closed":
            raise ApiError(409, "บิลนี้ชำระแล้ว", "ALREADY_PAID")
        cur.execute("""SELECT COUNT(*) AS n FROM order_items oi JOIN orders o ON o.id=oi.order_id
                       WHERE o.session_id=%s AND oi.status IN ('pending','cooking')""", (session_id,))
        if cur.fetchone()["n"] > 0:
            raise ApiError(409, "ยังมีรายการที่รอทำ/กำลังทำ ปิดบิลไม่ได้ (ยกเลิกรายการที่รอทำ หรือรอให้ครัวทำเสร็จ)",
                           "ITEMS_IN_PROGRESS")
        cur.execute("""SELECT oi.id FROM order_items oi JOIN orders o ON o.id=oi.order_id
                       WHERE o.session_id=%s AND oi.status='ready'""", (session_id,))
        for r in cur.fetchall():  # ของที่ทำเสร็จแต่ยังไม่ได้กดเสิร์ฟ = ถือว่าส่งมอบแล้วตอนปิดบิล
            cur.execute("UPDATE order_items SET status='served', served_at=now() WHERE id=%s", (r["id"],))
            _log(cur, r["id"], "ready", "served", user["id"], "เสิร์ฟอัตโนมัติตอนปิดบิล")
        cur.execute("SELECT total_amount FROM v_session_totals WHERE session_id=%s", (session_id,))
        total = cur.fetchone()["total_amount"]
        if total <= 0:
            raise ApiError(409, "ไม่มีรายการให้ชำระ (ถ้าไม่ได้สั่งอะไร ให้ใช้ปิดบิลเปล่า)", "EMPTY_BILL")
        cur.execute("SELECT pg_advisory_xact_lock(7001)")  # กันเลขใบเสร็จซ้ำเมื่อชำระพร้อมกัน
        day = datetime.datetime.now(TZ).strftime("%Y%m%d")
        cur.execute("SELECT COUNT(*) AS n FROM receipts WHERE receipt_no LIKE %s", ("R%s-%%" % day,))
        receipt_no = "R%s-%04d" % (day, cur.fetchone()["n"] + 1)
        cur.execute("INSERT INTO payments (session_id, method, amount, received_by) VALUES (%s,%s,%s,%s)",
                    (session_id, method, total, user["id"]))
        cur.execute("INSERT INTO receipts (session_id, receipt_no, total_amount) VALUES (%s,%s,%s)",
                    (session_id, receipt_no, total))
        cur.execute("UPDATE table_sessions SET status='closed', closed_by=%s, closed_at=now() WHERE id=%s",
                    (user["id"], session_id))
        points = 0
        if s["member_id"]:
            cur.execute("SELECT value FROM app_settings WHERE key='baht_per_point'")
            bpp = max(1, int(cur.fetchone()["value"]))
            points = int(total // bpp)
            if points > 0:
                cur.execute("UPDATE members SET points=points+%s WHERE id=%s", (points, s["member_id"]))
                cur.execute("INSERT INTO point_logs (member_id, session_id, points, reason) VALUES (%s,%s,%s,%s)",
                            (s["member_id"], session_id, points, "ได้แต้มจากบิล " + receipt_no))
    hub.emit("session.closed", {"session_id": session_id}, hub.session_channels(session_id))
    out = receipt_view(session_id)
    out["points_earned"] = points
    return out


def receipt_view(session_id):
    r = one("""SELECT r.receipt_no, r.total_amount, r.issued_at, p.method, p.paid_at, u.full_name AS cashier,
                      t.table_no, s.type, s.id AS session_id
               FROM receipts r JOIN payments p ON p.session_id=r.session_id
               JOIN table_sessions s ON s.id=r.session_id LEFT JOIN tables t ON t.id=s.table_id
               LEFT JOIN users u ON u.id=p.received_by WHERE r.session_id=%s""", (session_id,))
    if not r:
        raise ApiError(404, "ยังไม่มีใบเสร็จ (บิลยังไม่ปิด)", "NOT_FOUND")
    items = all_("""SELECT oi.item_name, oi.quantity, oi.unit_price, v.line_total,
                           COALESCE((SELECT string_agg(option_name, ', ' ORDER BY id)
                                     FROM order_item_options WHERE order_item_id=oi.id), '') AS options
                    FROM order_items oi JOIN orders o ON o.id=oi.order_id
                    JOIN v_order_item_amounts v ON v.order_item_id=oi.id
                    WHERE o.session_id=%s AND oi.status<>'cancelled' ORDER BY oi.id""", (session_id,))
    r["items"] = items
    r["shop_name"] = "ร้านครัวนนท์"
    return r
