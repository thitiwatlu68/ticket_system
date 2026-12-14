"""ส่วนที่ลูกค้าใช้ (ผ่าน QR token) + เมนู + ลิงก์/QR"""
import os
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field

from .. import services as svc
from ..auth import actor, customer_session, make_token, require_roles, verify_login
from ..db import all_, one, tx
from ..util import ApiError, jsonable

router = APIRouter(prefix="/api/v1")


def build_menu(include_inactive=False):
    cond = "" if include_inactive else "WHERE m.is_active AND c.is_active"
    items = all_("""SELECT c.id AS category_id, c.name AS category, c.is_active AS cat_active, m.id, m.name,
                           m.price, m.availability, m.is_active
                    FROM menu_items m JOIN categories c ON c.id=m.category_id %s
                    ORDER BY c.sort_order, c.id, m.id""" % cond)
    ocond = "" if include_inactive else "WHERE o.is_active"
    rows = all_("""SELECT g.id AS group_id, g.menu_item_id, g.name AS group_name, g.is_required, g.max_select,
                          o.id AS option_id, o.name, o.extra_price, o.is_active,
                          (i.id IS NULL OR (i.is_active AND i.status<>'out')) AS available
                   FROM menu_option_groups g LEFT JOIN menu_options o ON o.group_id=g.id %s
                   LEFT JOIN ingredients i ON i.id=o.ingredient_id
                   ORDER BY g.id, o.id""" % ("AND o.is_active" if not include_inactive else ""))
    groups = {}
    for r in rows:
        g = groups.setdefault(r["group_id"], {
            "id": r["group_id"], "menu_item_id": r["menu_item_id"], "name": r["group_name"],
            "is_required": r["is_required"], "max_select": r["max_select"], "options": []})
        if r["option_id"]:
            g["options"].append({"id": r["option_id"], "name": r["name"],
                                 "extra_price": r["extra_price"], "is_active": r["is_active"],
                                 "available": r["available"]})
    by_item = {}
    for g in groups.values():
        by_item.setdefault(g["menu_item_id"], []).append(g)
    cats = {}
    for it in items:
        c = cats.setdefault(it["category_id"], {"id": it["category_id"], "name": it["category"],
                                                "is_active": it["cat_active"], "items": []})
        c["items"].append({"id": it["id"], "name": it["name"], "price": it["price"],
                           "availability": it["availability"], "is_active": it["is_active"],
                           "option_groups": by_item.get(it["id"], [])})
    return {"categories": list(cats.values())}


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn):
    u = verify_login(body.username, body.password)
    return {"access_token": make_token(u), "role": u["role"], "full_name": u["full_name"]}


@router.get("/menu")
def get_menu():
    return jsonable(build_menu())


@router.get("/table-entry/{table_no}")
def table_entry(table_no: str):
    """Resolve printed table QR for Django; FastAPI alone accesses business data."""
    session = one("""SELECT s.qr_token FROM table_sessions s JOIN tables t ON t.id=s.table_id
                     WHERE t.table_no=%s AND t.is_active AND s.status<>'closed'""", (table_no,))
    if not session:
        raise ApiError(404, "ยังไม่เปิดบิล", "NO_OPEN_SESSION")
    return {"qr_token": session["qr_token"]}


# ---------- ลูกค้า ----------
@router.get("/sessions/current")
def sessions_current(sess=Depends(customer_session)):
    return jsonable(svc.session_view(sess["id"]))


class ItemIn(BaseModel):
    menu_item_id: int
    quantity: int = Field(ge=1, le=50)
    option_ids: List[int] = []
    note: Optional[str] = Field(default=None, max_length=200)


class OrderIn(BaseModel):
    items: List[ItemIn] = Field(min_length=1, max_length=30)
    note: Optional[str] = Field(default=None, max_length=300)
    session_id: Optional[int] = None  # พนักงานสั่งแทนลูกค้าต้องระบุ


@router.post("/orders", status_code=201)
def create_order(body: OrderIn, authorization: str = Header(default=""),
                 x_session_token: str = Header(default="")):
    a = actor(authorization, x_session_token)
    if a["kind"] == "customer":
        return jsonable(svc.create_order(a["session"]["id"], None, body.items, body.note, True))
    if a["user"]["role"] != "front_staff":
        raise ApiError(403, "ไม่มีสิทธิ์ทำรายการนี้", "FORBIDDEN")
    if not body.session_id:
        raise ApiError(400, "พนักงานต้องระบุ session_id", "VALIDATION_ERROR")
    return jsonable(svc.create_order(body.session_id, a["user"]["id"], body.items, body.note, False))


class CancelIn(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=200)


@router.post("/order-items/{item_id}/cancel")
def cancel_item(item_id: int, body: CancelIn, authorization: str = Header(default=""),
                x_session_token: str = Header(default="")):
    a = actor(authorization, x_session_token)
    if a["kind"] == "customer":
        return svc.cancel_item(item_id, None, a["session"], body.reason)
    if a["user"]["role"] not in ("front_staff", "owner"):
        raise ApiError(403, "ไม่มีสิทธิ์ยกเลิกรายการ", "FORBIDDEN")
    return svc.cancel_item(item_id, a["user"], None, body.reason)


@router.post("/sessions/current/request-bill")
def request_bill(sess=Depends(customer_session)):
    return jsonable(svc.request_bill(sess))


class MemberIn(BaseModel):
    phone: str
    display_name: Optional[str] = Field(default=None, max_length=100)
    consent: bool = False


@router.post("/sessions/current/member")
def link_member(body: MemberIn, sess=Depends(customer_session)):
    """สมัคร/ผูกสมาชิกแต้มสะสม: ต้องกดยินยอม PDPA เสมอ จึงจะเก็บเบอร์โทร"""
    if not body.consent:
        raise ApiError(400, "ต้องกดยินยอมให้เก็บข้อมูลส่วนบุคคล (PDPA) ก่อน", "CONSENT_REQUIRED")
    phone = re.sub(r"[\s-]", "", body.phone)
    if not re.fullmatch(r"0\d{8,9}", phone):
        raise ApiError(400, "เบอร์โทรไม่ถูกต้อง (เช่น 0812345678)", "VALIDATION_ERROR")
    with tx() as cur:
        cur.execute("""INSERT INTO members (phone, display_name, pdpa_consent_at) VALUES (%s,%s,now())
                       ON CONFLICT (phone) DO UPDATE SET display_name=COALESCE(EXCLUDED.display_name, members.display_name)
                       RETURNING id""", (phone, body.display_name))
        mid = cur.fetchone()["id"]
        cur.execute("UPDATE table_sessions SET member_id=%s WHERE id=%s", (mid, sess["id"]))
    return jsonable(svc.session_view(sess["id"]))


# ---------- ลิงก์ / QR (พนักงาน) ----------
def base_url(request: Request):
    return (os.environ.get("PUBLIC_BASE_URL") or str(request.base_url)).rstrip("/")


@router.get("/sessions/{session_id}/link")
def session_link(session_id: int, request: Request,
                 user=Depends(require_roles("front_staff", "owner"))):
    s = one("SELECT qr_token, status FROM table_sessions WHERE id=%s", (session_id,))
    if not s:
        raise ApiError(404, "ไม่พบบิล", "NOT_FOUND")
    if s["status"] == "closed":
        raise ApiError(409, "บิลปิดแล้ว", "SESSION_CLOSED")
    url = "%s/order?t=%s" % (base_url(request), s["qr_token"])
    return {"url": url, "qr_svg": svc.qr_svg(url)}


@router.get("/tables/{table_id}/link")
def table_link(table_id: int, request: Request, user=Depends(require_roles("front_staff", "owner"))):
    """QR ประจำโต๊ะแบบพิมพ์ติดโต๊ะ: สแกนแล้วพาไปบิลที่เปิดอยู่ของโต๊ะนั้น"""
    t = one("SELECT table_no FROM tables WHERE id=%s", (table_id,))
    if not t:
        raise ApiError(404, "ไม่พบโต๊ะ", "NOT_FOUND")
    url = "%s/t/%s" % (base_url(request), t["table_no"])
    return {"table_no": t["table_no"], "url": url, "qr_svg": svc.qr_svg(url)}
