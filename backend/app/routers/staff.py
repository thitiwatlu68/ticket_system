"""พนักงานหน้าร้าน + ครัว: ผังโต๊ะ เปิดบิล คิวครัว เปลี่ยนสถานะ ชำระเงิน ใบเสร็จ"""
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import services as svc
from ..auth import current_user, require_roles
from ..db import all_, get_setting, one, tx
from ..util import ApiError, jsonable
from ..ws import hub

router = APIRouter(prefix="/api/v1")
ANY_STAFF = require_roles("front_staff", "kitchen", "owner")


# ---------- ผังโต๊ะ / กระดานหน้าร้าน ----------
def _tables():
    return all_("""
        SELECT t.id, t.table_no, t.seats, s.id AS session_id, s.status AS session_status,
               s.opened_at, s.bill_requested_at, COALESCE(v.total_amount, 0) AS total_amount,
               (SELECT COUNT(*) FROM order_items oi JOIN orders o ON o.id=oi.order_id
                 WHERE o.session_id=s.id AND oi.status='ready') AS ready_count,
               (SELECT COUNT(*) FROM order_items oi JOIN orders o ON o.id=oi.order_id
                 WHERE o.session_id=s.id AND oi.status IN ('pending','cooking')) AS in_progress_count
        FROM tables t LEFT JOIN table_sessions s ON s.table_id=t.id AND s.status<>'closed'
        LEFT JOIN v_session_totals v ON v.session_id=s.id
        WHERE t.is_active ORDER BY t.table_no""")


@router.get("/tables")
def get_tables(user=Depends(require_roles("front_staff", "owner"))):
    return jsonable(_tables())


@router.get("/front/board")
def front_board(user=Depends(require_roles("front_staff", "owner"))):
    takeaways = all_("""
        SELECT s.id AS session_id, s.status AS session_status, s.opened_at, s.bill_requested_at,
               COALESCE(v.total_amount,0) AS total_amount,
               (SELECT COUNT(*) FROM order_items oi JOIN orders o ON o.id=oi.order_id
                 WHERE o.session_id=s.id AND oi.status='ready') AS ready_count,
               (SELECT COUNT(*) FROM order_items oi JOIN orders o ON o.id=oi.order_id
                 WHERE o.session_id=s.id AND oi.status IN ('pending','cooking')) AS in_progress_count
        FROM table_sessions s LEFT JOIN v_session_totals v ON v.session_id=s.id
        WHERE s.type='takeaway' AND s.status<>'closed' ORDER BY s.id""")
    ready = all_("""
        SELECT oi.id, oi.item_name, oi.quantity, oi.ready_at, s.id AS session_id, t.table_no, s.type
        FROM order_items oi JOIN orders o ON o.id=oi.order_id JOIN table_sessions s ON s.id=o.session_id
        LEFT JOIN tables t ON t.id=s.table_id
        WHERE oi.status='ready' AND s.status<>'closed' ORDER BY oi.ready_at, oi.id""")
    overdue = all_("""
        SELECT oi.id, oi.item_name, oi.quantity, oi.status, oi.created_at,
               s.id AS session_id, t.table_no, s.type,
               FLOOR(EXTRACT(EPOCH FROM (now()-oi.created_at))/60)::int AS waiting_minutes
        FROM order_items oi JOIN orders o ON o.id=oi.order_id
        JOIN table_sessions s ON s.id=o.session_id LEFT JOIN tables t ON t.id=s.table_id
        WHERE oi.status IN ('pending','cooking') AND s.status<>'closed'
          AND oi.created_at <= now() - make_interval(mins => %s)
        ORDER BY oi.created_at, oi.id""", (int(get_setting("kitchen_alert_minutes", "20")),))
    return jsonable({"tables": _tables(), "takeaways": takeaways, "ready_items": ready,
                     "overdue_items": overdue})


@router.get("/sessions/{session_id}")
def get_session(session_id: int, user=Depends(require_roles("front_staff", "owner"))):
    return jsonable(svc.session_view(session_id))


@router.post("/tables/{table_id}/sessions", status_code=201)
def open_session(table_id: int, user=Depends(require_roles("front_staff"))):
    return jsonable(svc.open_dine_in(table_id, user["id"]))


@router.post("/sessions/takeaway", status_code=201)
def open_takeaway(user=Depends(require_roles("front_staff"))):
    return jsonable(svc.open_takeaway(user["id"]))


class PayIn(BaseModel):
    method: str


@router.post("/sessions/{session_id}/pay")
def pay(session_id: int, body: PayIn, user=Depends(require_roles("front_staff"))):
    if body.method not in ("cash", "qr"):
        raise ApiError(400, "วิธีชำระต้องเป็น cash หรือ qr", "VALIDATION_ERROR")
    return jsonable(svc.pay(session_id, body.method, user))


@router.get("/sessions/{session_id}/receipt")
def receipt(session_id: int, user=Depends(require_roles("front_staff", "owner"))):
    return jsonable(svc.receipt_view(session_id))


class CloseEmptyIn(BaseModel):
    reason: Optional[str] = None


@router.post("/sessions/{session_id}/close-empty")
def close_empty(session_id: int, user=Depends(require_roles("front_staff", "owner"))):
    """ปิดบิลเปล่า (เปิดโต๊ะแล้วลูกค้าไม่สั่ง หรือรายการทั้งหมดถูกยกเลิก) เพื่อเคลียร์โต๊ะ"""
    with tx() as cur:
        cur.execute("SELECT status FROM table_sessions WHERE id=%s FOR UPDATE", (session_id,))
        s = cur.fetchone()
        if not s:
            raise ApiError(404, "ไม่พบบิล", "NOT_FOUND")
        if s["status"] == "closed":
            raise ApiError(409, "บิลนี้ปิดแล้ว", "SESSION_CLOSED")
        cur.execute("""SELECT COUNT(*) AS n FROM order_items oi JOIN orders o ON o.id=oi.order_id
                       WHERE o.session_id=%s AND oi.status<>'cancelled'""", (session_id,))
        if cur.fetchone()["n"] > 0:
            raise ApiError(409, "บิลนี้มีรายการอาหาร ต้องชำระเงินตามปกติ", "HAS_ITEMS")
        cur.execute("UPDATE table_sessions SET status='closed', closed_by=%s, closed_at=now() WHERE id=%s",
                    (user["id"], session_id))
    hub.emit("session.closed", {"session_id": session_id}, hub.session_channels(session_id))
    return {"session_id": session_id, "status": "closed"}


# ---------- ครัว ----------
@router.get("/kitchen/queue")
def kitchen_queue(user=Depends(ANY_STAFF)):
    alert = int(get_setting("kitchen_alert_minutes", "20"))
    rows = all_("""
        SELECT oi.id, oi.item_name, oi.quantity, oi.status, oi.note, oi.created_at, oi.claimed_by,
               cu.full_name AS claimed_by_name, t.table_no, s.type, s.id AS session_id,
               EXTRACT(EPOCH FROM (now() - oi.created_at))::int / 60 AS waiting_minutes,
               COALESCE((SELECT string_agg(option_name, ', ' ORDER BY id)
                         FROM order_item_options WHERE order_item_id=oi.id), '') AS options
        FROM order_items oi JOIN orders o ON o.id=oi.order_id
        JOIN table_sessions s ON s.id=o.session_id LEFT JOIN tables t ON t.id=s.table_id
        LEFT JOIN users cu ON cu.id=oi.claimed_by
        WHERE oi.status IN ('pending','cooking') ORDER BY oi.created_at, oi.id""")
    for r in rows:
        r["overdue"] = r["waiting_minutes"] >= alert
    ready = one("SELECT COUNT(*) AS n FROM order_items WHERE status='ready'")["n"]
    return jsonable({"items": rows, "alert_minutes": alert, "ready_count": ready})


@router.post("/order-items/{item_id}/claim")
def claim(item_id: int, user=Depends(require_roles("kitchen"))):
    return svc.change_status(item_id, "cooking", user)


class StatusIn(BaseModel):
    status: str


@router.patch("/order-items/{item_id}/status")
def set_status(item_id: int, body: StatusIn, user=Depends(ANY_STAFF)):
    if body.status == "ready" and user["role"] in ("kitchen", "owner"):
        return svc.change_status(item_id, "ready", user)
    if body.status == "served" and user["role"] in ("front_staff", "owner"):
        return svc.change_status(item_id, "served", user)
    if body.status in ("ready", "served"):
        raise ApiError(403, "บทบาทนี้เปลี่ยนเป็นสถานะนี้ไม่ได้", "FORBIDDEN")
    raise ApiError(400, "status ต้องเป็น ready หรือ served", "VALIDATION_ERROR")


class AvailIn(BaseModel):
    availability: str


@router.patch("/menu-items/{item_id}/availability")
def set_availability(item_id: int, body: AvailIn, user=Depends(require_roles("kitchen", "owner"))):
    if body.availability not in ("available", "sold_out"):
        raise ApiError(400, "availability ต้องเป็น available หรือ sold_out", "VALIDATION_ERROR")
    with tx() as cur:
        cur.execute("SELECT name, availability FROM menu_items WHERE id=%s FOR UPDATE", (item_id,))
        m = cur.fetchone()
        if not m:
            raise ApiError(404, "ไม่พบเมนู", "NOT_FOUND")
        if m["availability"] != body.availability:
            cur.execute("UPDATE menu_items SET availability=%s WHERE id=%s", (body.availability, item_id))
            cur.execute("INSERT INTO availability_logs (menu_item_id, status, changed_by) VALUES (%s,%s,%s)",
                        (item_id, body.availability, user["id"]))
    res = {"menu_item_id": item_id, "name": m["name"], "availability": body.availability, "by": user["username"]}
    hub.emit("menu.availability_changed", res, ["*"])
    return res


# ---------- วัตถุดิบ / ตั้งค่า (อ่าน) ----------
@router.get("/ingredients")
def list_ingredients(user=Depends(ANY_STAFF)):
    return jsonable(all_("""SELECT i.id, i.name, i.unit, i.status, i.updated_at, i.category_id,
                           COALESCE(c.name,'อื่นๆ') AS category_name, COALESCE(c.sort_order,999) AS category_sort_order
                           FROM ingredients i LEFT JOIN ingredient_categories c ON c.id=i.category_id
                           WHERE i.is_active ORDER BY c.sort_order NULLS LAST,c.id,i.name"""))


@router.get("/ingredient-categories")
def list_ingredient_categories(user=Depends(ANY_STAFF)):
    return jsonable(all_("SELECT id,name,sort_order FROM ingredient_categories WHERE is_active ORDER BY sort_order,id"))


class StockIn(BaseModel):
    status: str


@router.patch("/ingredients/{ing_id}/status")
def set_ingredient_status(ing_id: int, body: StockIn, user=Depends(require_roles("kitchen", "owner"))):
    if body.status not in ("available", "low", "out"):
        raise ApiError(400, "status ต้องเป็น available, low หรือ out", "VALIDATION_ERROR")
    r = one("""UPDATE ingredients SET status=%s, updated_by=%s, updated_at=now() WHERE id=%s AND is_active
               RETURNING id, name, status""", (body.status, user["id"], ing_id))
    if not r:
        raise ApiError(404, "ไม่พบวัตถุดิบ", "NOT_FOUND")
    hub.emit("ingredient.status_changed", {**r, "by": user["username"]}, ["*"])
    return jsonable(r)


@router.get("/settings")
def get_settings(user=Depends(ANY_STAFF)):
    return {r["key"]: r["value"] for r in all_("SELECT key, value FROM app_settings")}
