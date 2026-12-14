"""เจ้าของร้าน: ผู้ใช้/สิทธิ์ โต๊ะ เมนู วัตถุดิบ ค่าใช้จ่าย ตั้งค่า แก้สถานะออเดอร์ รีเซ็ตเดโม"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from psycopg import errors as pgerr
from pydantic import BaseModel, Field

from .. import services as svc
from ..auth import hash_password, require_roles
from ..db import DSN, all_, one, tx
from ..util import ApiError, jsonable, parse_range
from ..ws import hub
from .public import build_menu

router = APIRouter(prefix="/api/v1/admin")
OWNER = require_roles("owner")
ROLES = ("front_staff", "kitchen", "owner")


def _dup(e_msg):
    raise ApiError(409, e_msg, "DUPLICATE")


# ---------------------------------------------------------------- ผู้ใช้
class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)
    full_name: str = Field(min_length=1, max_length=100)
    role: str


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=100)
    role: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=100)


@router.get("/users")
def list_users(q: str = "", user=Depends(OWNER)):
    return jsonable(all_("""SELECT id, username, full_name, role, is_active, created_at FROM users
                            WHERE username ILIKE %s OR full_name ILIKE %s ORDER BY id""",
                         ("%" + q + "%", "%" + q + "%")))


@router.post("/users", status_code=201)
def create_user(body: UserIn, user=Depends(OWNER)):
    if body.role not in ROLES:
        raise ApiError(400, "role ไม่ถูกต้อง", "VALIDATION_ERROR")
    try:
        r = one("""INSERT INTO users (username, password_hash, full_name, role) VALUES (%s,%s,%s,%s)
                   RETURNING id, username, full_name, role, is_active""",
                (body.username, hash_password(body.password), body.full_name, body.role))
    except pgerr.UniqueViolation:
        _dup("ชื่อผู้ใช้นี้ถูกใช้แล้ว")
    return jsonable(r)


@router.put("/users/{uid}")
def update_user(uid: int, body: UserUpdate, user=Depends(OWNER)):
    if uid == user["id"] and (body.is_active is False or (body.role and body.role != "owner")):
        raise ApiError(400, "ปิดบัญชีหรือลดสิทธิ์ตัวเองไม่ได้", "VALIDATION_ERROR")
    if body.role and body.role not in ROLES:
        raise ApiError(400, "role ไม่ถูกต้อง", "VALIDATION_ERROR")
    sets, args = [], []
    for col, val in (("full_name", body.full_name), ("role", body.role), ("is_active", body.is_active)):
        if val is not None:
            sets.append(col + "=%s")
            args.append(val)
    if body.password:
        sets.append("password_hash=%s")
        args.append(hash_password(body.password))
    if not sets:
        raise ApiError(400, "ไม่มีข้อมูลให้แก้", "VALIDATION_ERROR")
    r = one("UPDATE users SET " + ", ".join(sets) + " WHERE id=%s RETURNING id, username, full_name, role, is_active",
            args + [uid])
    if not r:
        raise ApiError(404, "ไม่พบผู้ใช้", "NOT_FOUND")
    return jsonable(r)


@router.delete("/users/{uid}")
def delete_user(uid: int, user=Depends(OWNER)):
    """'ลบ' = ปิดใช้งานบัญชี (เก็บประวัติเพื่อตรวจสอบย้อนหลังว่าใครทำรายการ)"""
    if uid == user["id"]:
        raise ApiError(400, "ลบบัญชีตัวเองไม่ได้", "VALIDATION_ERROR")
    r = one("UPDATE users SET is_active=FALSE WHERE id=%s RETURNING id", (uid,))
    if not r:
        raise ApiError(404, "ไม่พบผู้ใช้", "NOT_FOUND")
    return {"id": uid, "is_active": False}


# ---------------------------------------------------------------- โต๊ะ
class TableIn(BaseModel):
    table_no: str = Field(min_length=1, max_length=10)
    seats: int = Field(default=4, ge=1, le=30)


class TableUpdate(BaseModel):
    table_no: Optional[str] = Field(default=None, max_length=10)
    seats: Optional[int] = Field(default=None, ge=1, le=30)
    is_active: Optional[bool] = None


@router.get("/tables")
def admin_tables(user=Depends(OWNER)):
    return jsonable(all_("""SELECT t.id, t.table_no, t.seats, t.is_active,
                                   (s.id IS NOT NULL) AS occupied
                            FROM tables t LEFT JOIN table_sessions s ON s.table_id=t.id AND s.status<>'closed'
                            ORDER BY t.table_no"""))


@router.post("/tables", status_code=201)
def create_table(body: TableIn, user=Depends(OWNER)):
    try:
        return jsonable(one("INSERT INTO tables (table_no, seats) VALUES (%s,%s) RETURNING id, table_no, seats, is_active",
                            (body.table_no, body.seats)))
    except pgerr.UniqueViolation:
        _dup("มีโต๊ะหมายเลขนี้แล้ว")


@router.put("/tables/{tid}")
def update_table(tid: int, body: TableUpdate, user=Depends(OWNER)):
    if body.is_active is False and one("SELECT 1 AS x FROM table_sessions WHERE table_id=%s AND status<>'closed'", (tid,)):
        raise ApiError(409, "โต๊ะนี้มีลูกค้าอยู่ ปิดใช้งานไม่ได้", "TABLE_BUSY")
    sets, args = [], []
    for col, val in (("table_no", body.table_no), ("seats", body.seats), ("is_active", body.is_active)):
        if val is not None:
            sets.append(col + "=%s")
            args.append(val)
    if not sets:
        raise ApiError(400, "ไม่มีข้อมูลให้แก้", "VALIDATION_ERROR")
    try:
        r = one("UPDATE tables SET " + ", ".join(sets) + " WHERE id=%s RETURNING id, table_no, seats, is_active",
                args + [tid])
    except pgerr.UniqueViolation:
        _dup("มีโต๊ะหมายเลขนี้แล้ว")
    if not r:
        raise ApiError(404, "ไม่พบโต๊ะ", "NOT_FOUND")
    return jsonable(r)


@router.delete("/tables/{tid}")
def delete_table(tid: int, user=Depends(OWNER)):
    return update_table(tid, TableUpdate(is_active=False), user)


# ---------------------------------------------------------------- หมวดหมู่ / เมนู
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=100)
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


@router.get("/menu")
def admin_menu(user=Depends(OWNER)):
    return jsonable(build_menu(include_inactive=True))


@router.post("/categories", status_code=201)
def create_category(body: CategoryIn, user=Depends(OWNER)):
    try:
        return jsonable(one("INSERT INTO categories (name, sort_order) VALUES (%s,%s) RETURNING id, name, sort_order",
                            (body.name, body.sort_order)))
    except pgerr.UniqueViolation:
        _dup("มีหมวดหมู่ชื่อนี้แล้ว")


@router.put("/categories/{cid}")
def update_category(cid: int, body: CategoryUpdate, user=Depends(OWNER)):
    sets, args = [], []
    for col, val in (("name", body.name), ("sort_order", body.sort_order), ("is_active", body.is_active)):
        if val is not None:
            sets.append(col + "=%s")
            args.append(val)
    if not sets:
        raise ApiError(400, "ไม่มีข้อมูลให้แก้", "VALIDATION_ERROR")
    try:
        r = one("UPDATE categories SET " + ", ".join(sets) + " WHERE id=%s RETURNING id, name, sort_order, is_active",
                args + [cid])
    except pgerr.UniqueViolation:
        _dup("มีหมวดหมู่ชื่อนี้แล้ว")
    if not r:
        raise ApiError(404, "ไม่พบหมวดหมู่", "NOT_FOUND")
    return jsonable(r)


@router.delete("/categories/{cid}")
def delete_category(cid: int, user=Depends(OWNER)):
    return update_category(cid, CategoryUpdate(is_active=False), user)


class MenuItemIn(BaseModel):
    category_id: int
    name: str = Field(min_length=1, max_length=150)
    price: float = Field(ge=0, le=100000)


class MenuItemUpdate(BaseModel):
    category_id: Optional[int] = None
    name: Optional[str] = Field(default=None, max_length=150)
    price: Optional[float] = Field(default=None, ge=0, le=100000)
    is_active: Optional[bool] = None


@router.post("/menu-items", status_code=201)
def create_menu_item(body: MenuItemIn, user=Depends(OWNER)):
    try:
        r = one("""INSERT INTO menu_items (category_id, name, price) VALUES (%s,%s,%s)
                   RETURNING id, category_id, name, price, availability, is_active""",
                (body.category_id, body.name, body.price))
    except pgerr.ForeignKeyViolation:
        raise ApiError(404, "ไม่พบหมวดหมู่", "NOT_FOUND")
    hub.emit("menu.availability_changed", {"menu_item_id": r["id"], "name": r["name"]}, ["*"])
    return jsonable(r)


@router.put("/menu-items/{mid}")
def update_menu_item(mid: int, body: MenuItemUpdate, user=Depends(OWNER)):
    sets, args = [], []
    for col, val in (("category_id", body.category_id), ("name", body.name),
                     ("price", body.price), ("is_active", body.is_active)):
        if val is not None:
            sets.append(col + "=%s")
            args.append(val)
    if not sets:
        raise ApiError(400, "ไม่มีข้อมูลให้แก้", "VALIDATION_ERROR")
    r = one("UPDATE menu_items SET " + ", ".join(sets) +
            " WHERE id=%s RETURNING id, category_id, name, price, availability, is_active", args + [mid])
    if not r:
        raise ApiError(404, "ไม่พบเมนู", "NOT_FOUND")
    hub.emit("menu.availability_changed", {"menu_item_id": mid, "name": r["name"]}, ["*"])
    return jsonable(r)


@router.delete("/menu-items/{mid}")
def delete_menu_item(mid: int, user=Depends(OWNER)):
    """ลบ = ซ่อนจากเมนู (ออเดอร์เก่ายังอ้างอิงได้ ราคา/ชื่อใน order_items เป็น snapshot)"""
    return update_menu_item(mid, MenuItemUpdate(is_active=False), user)


class OptionIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    extra_price: float = Field(default=0, ge=0, le=100000)


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    is_required: bool = False
    max_select: int = Field(default=1, ge=1, le=10)
    options: List[OptionIn] = []


class GroupUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=100)
    is_required: Optional[bool] = None
    max_select: Optional[int] = Field(default=None, ge=1, le=10)


class OptionUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=100)
    extra_price: Optional[float] = Field(default=None, ge=0, le=100000)
    is_active: Optional[bool] = None


@router.post("/menu-items/{mid}/option-groups", status_code=201)
def create_group(mid: int, body: GroupIn, user=Depends(OWNER)):
    with tx() as cur:
        cur.execute("SELECT 1 FROM menu_items WHERE id=%s", (mid,))
        if not cur.fetchone():
            raise ApiError(404, "ไม่พบเมนู", "NOT_FOUND")
        cur.execute("""INSERT INTO menu_option_groups (menu_item_id, name, is_required, max_select)
                       VALUES (%s,%s,%s,%s) RETURNING id""", (mid, body.name, body.is_required, body.max_select))
        gid = cur.fetchone()["id"]
        for o in body.options:
            cur.execute("INSERT INTO menu_options (group_id, name, extra_price) VALUES (%s,%s,%s)",
                        (gid, o.name, o.extra_price))
    return {"id": gid}


@router.put("/option-groups/{gid}")
def update_group(gid: int, body: GroupUpdate, user=Depends(OWNER)):
    sets, args = [], []
    for col, val in (("name", body.name), ("is_required", body.is_required), ("max_select", body.max_select)):
        if val is not None:
            sets.append(col + "=%s")
            args.append(val)
    if not sets:
        raise ApiError(400, "ไม่มีข้อมูลให้แก้", "VALIDATION_ERROR")
    r = one("UPDATE menu_option_groups SET " + ", ".join(sets) + " WHERE id=%s RETURNING id", args + [gid])
    if not r:
        raise ApiError(404, "ไม่พบกลุ่มตัวเลือก", "NOT_FOUND")
    return r


@router.delete("/option-groups/{gid}")
def delete_group(gid: int, user=Depends(OWNER)):
    """ถ้าเคยถูกใช้ในออเดอร์แล้วลบจริงไม่ได้ -> ปิดตัวเลือกทั้งหมดในกลุ่มแทน"""
    try:
        with tx() as cur:
            cur.execute("DELETE FROM menu_option_groups WHERE id=%s", (gid,))
            if cur.rowcount == 0:
                raise ApiError(404, "ไม่พบกลุ่มตัวเลือก", "NOT_FOUND")
        return {"id": gid, "deleted": True}
    except pgerr.ForeignKeyViolation:
        one("UPDATE menu_options SET is_active=FALSE WHERE group_id=%s RETURNING 1", (gid,))
        return {"id": gid, "deleted": False, "deactivated": True}


@router.post("/option-groups/{gid}/options", status_code=201)
def create_option(gid: int, body: OptionIn, user=Depends(OWNER)):
    try:
        return jsonable(one("INSERT INTO menu_options (group_id, name, extra_price) VALUES (%s,%s,%s) RETURNING id, name, extra_price",
                            (gid, body.name, body.extra_price)))
    except pgerr.ForeignKeyViolation:
        raise ApiError(404, "ไม่พบกลุ่มตัวเลือก", "NOT_FOUND")


@router.put("/options/{oid}")
def update_option(oid: int, body: OptionUpdate, user=Depends(OWNER)):
    sets, args = [], []
    for col, val in (("name", body.name), ("extra_price", body.extra_price), ("is_active", body.is_active)):
        if val is not None:
            sets.append(col + "=%s")
            args.append(val)
    if not sets:
        raise ApiError(400, "ไม่มีข้อมูลให้แก้", "VALIDATION_ERROR")
    r = one("UPDATE menu_options SET " + ", ".join(sets) + " WHERE id=%s RETURNING id, name, extra_price, is_active",
            args + [oid])
    if not r:
        raise ApiError(404, "ไม่พบตัวเลือก", "NOT_FOUND")
    return jsonable(r)


# ---------------------------------------------------------------- วัตถุดิบ
class IngredientIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    unit: str = Field(default="หน่วย", max_length=20)
    category_id: Optional[int] = Field(default=None, ge=1)


class IngredientUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=100)
    unit: Optional[str] = Field(default=None, max_length=20)
    is_active: Optional[bool] = None
    category_id: Optional[int] = Field(default=None, ge=1)


def ingredient_category(category_id):
    row = one("SELECT id FROM ingredient_categories WHERE is_active AND " +
              ("id=%s" if category_id is not None else "name='อื่นๆ'"),
              (category_id,) if category_id is not None else None)
    if not row:
        raise ApiError(400, "ไม่พบหมวดวัตถุดิบที่เลือก", "BAD_INGREDIENT_CATEGORY")
    return row['id']


@router.post("/ingredient-categories", status_code=201)
def create_ingredient_category(body: CategoryIn, user=Depends(OWNER)):
    try:
        row = one('INSERT INTO ingredient_categories(name,sort_order) VALUES (%s,%s) RETURNING id,name,sort_order', (body.name,body.sort_order))
    except pgerr.UniqueViolation:
        _dup('มีหมวดวัตถุดิบนี้แล้ว')
    hub.emit('ingredient.status_changed', {}, ['*'])
    return jsonable(row)


@router.get("/ingredients")
def admin_ingredients(user=Depends(OWNER)):
    return jsonable(all_("""SELECT i.id,i.name,i.unit,i.status,i.is_active,i.updated_at,i.category_id,
                           COALESCE(c.name,'อื่นๆ') AS category_name,COALESCE(c.sort_order,999) AS category_sort_order
                           FROM ingredients i LEFT JOIN ingredient_categories c ON c.id=i.category_id
                           ORDER BY c.sort_order NULLS LAST,c.id,i.name"""))


@router.post("/ingredients", status_code=201)
def create_ingredient(body: IngredientIn, user=Depends(OWNER)):
    category_id = ingredient_category(body.category_id)
    try:
        row = one("""INSERT INTO ingredients (name, unit, updated_by,category_id) VALUES (%s,%s,%s,%s)
                     RETURNING id, name, unit, status,category_id""", (body.name, body.unit, user["id"], category_id))
    except pgerr.UniqueViolation:
        _dup("มีวัตถุดิบชื่อนี้แล้ว")
    hub.emit('ingredient.status_changed', {'id':row['id'],'status':row['status']}, ['*'])
    return jsonable(row)


@router.put("/ingredients/{iid}")
def update_ingredient(iid: int, body: IngredientUpdate, user=Depends(OWNER)):
    sets, args = ["updated_by=%s", "updated_at=now()"], [user["id"]]
    if body.category_id is not None:
        sets.append('category_id=%s')
        args.append(ingredient_category(body.category_id))
    for col, val in (("name", body.name), ("unit", body.unit), ("is_active", body.is_active)):
        if val is not None:
            sets.append(col + "=%s")
            args.append(val)
    r = one("UPDATE ingredients SET " + ", ".join(sets) + " WHERE id=%s RETURNING id, name, unit, status, is_active",
            args + [iid])
    if not r:
        raise ApiError(404, "ไม่พบวัตถุดิบ", "NOT_FOUND")
    hub.emit("ingredient.status_changed", {"id": r["id"], "status": r["status"]}, ["*"])
    return jsonable(r)


@router.delete("/ingredients/{iid}")
def delete_ingredient(iid: int, user=Depends(OWNER)):
    return update_ingredient(iid, IngredientUpdate(is_active=False), user)


# ---------------------------------------------------------------- ค่าใช้จ่าย
class ExpenseIn(BaseModel):
    expense_date: str
    category_id: int
    amount: float = Field(gt=0, le=10000000)
    note: Optional[str] = Field(default=None, max_length=200)


class ExpCatIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.get("/expense-categories")
def expense_categories(user=Depends(OWNER)):
    return all_("SELECT id, name FROM expense_categories WHERE is_active ORDER BY id")


@router.post("/expense-categories", status_code=201)
def create_expense_category(body: ExpCatIn, user=Depends(OWNER)):
    try:
        return one("INSERT INTO expense_categories (name) VALUES (%s) RETURNING id, name", (body.name,))
    except pgerr.UniqueViolation:
        _dup("มีหมวดค่าใช้จ่ายนี้แล้ว")


@router.get("/expenses")
def list_expenses(date_from: Optional[str] = Query(default=None, alias="from"),
                  date_to: Optional[str] = Query(default=None, alias="to"), user=Depends(OWNER)):
    a, b = parse_range(date_from, date_to, 30)
    return jsonable(all_("""SELECT e.id, e.expense_date, e.category_id, c.name AS category, e.amount, e.note
                            FROM expenses e JOIN expense_categories c ON c.id=e.category_id
                            WHERE e.expense_date BETWEEN %s AND %s ORDER BY e.expense_date DESC, e.id DESC""",
                         (a, b)))


@router.post("/expenses", status_code=201)
def create_expense(body: ExpenseIn, user=Depends(OWNER)):
    a, _ = parse_range(body.expense_date, body.expense_date)
    try:
        return jsonable(one("""INSERT INTO expenses (expense_date, category_id, amount, note, created_by)
                               VALUES (%s,%s,%s,%s,%s) RETURNING id, expense_date, category_id, amount, note""",
                            (a, body.category_id, body.amount, body.note, user["id"])))
    except pgerr.ForeignKeyViolation:
        raise ApiError(404, "ไม่พบหมวดค่าใช้จ่าย", "NOT_FOUND")


@router.delete("/expenses/{eid}")
def delete_expense(eid: int, user=Depends(OWNER)):
    r = one("DELETE FROM expenses WHERE id=%s RETURNING id", (eid,))
    if not r:
        raise ApiError(404, "ไม่พบรายการ", "NOT_FOUND")
    return {"id": eid, "deleted": True}


# ---------------------------------------------------------------- ตั้งค่า
class SettingsIn(BaseModel):
    kitchen_alert_minutes: Optional[int] = Field(default=None, ge=1, le=240)
    baht_per_point: Optional[int] = Field(default=None, ge=1, le=10000)


@router.put("/settings")
def update_settings(body: SettingsIn, user=Depends(OWNER)):
    with tx() as cur:
        for k, v in body.model_dump(exclude_none=True).items():
            cur.execute("""INSERT INTO app_settings (key, value) VALUES (%s,%s)
                           ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value""", (k, str(v)))
        cur.execute("SELECT key, value FROM app_settings")
        return {r["key"]: r["value"] for r in cur.fetchall()}


# ---------------------------------------------------------------- ออเดอร์ภาพรวม / แก้สถานะ
@router.get("/orders")
def orders_overview(status: Optional[str] = None, date: Optional[str] = None,
                    session_id: Optional[int] = None, user=Depends(OWNER)):
    d, _ = parse_range(date, date)
    cond, args = ["(oi.created_at AT TIME ZONE 'Asia/Bangkok')::date = %s"], [d]
    if status:
        cond.append("oi.status=%s")
        args.append(status)
    if session_id:
        cond.append("s.id=%s")
        args.append(session_id)
    return jsonable(all_("""
        SELECT oi.id, oi.item_name, oi.quantity, oi.status, oi.created_at, oi.cancel_reason,
               s.id AS session_id, s.status AS session_status, t.table_no, s.type
        FROM order_items oi JOIN orders o ON o.id=oi.order_id JOIN table_sessions s ON s.id=o.session_id
        LEFT JOIN tables t ON t.id=s.table_id WHERE """ + " AND ".join(cond) +
        " ORDER BY oi.created_at DESC, oi.id DESC LIMIT 300", args))


class OverrideIn(BaseModel):
    status: str
    reason: str


@router.post("/order-items/{item_id}/override")
def override(item_id: int, body: OverrideIn, user=Depends(OWNER)):
    if body.status not in ("pending", "cooking", "ready", "served", "cancelled"):
        raise ApiError(400, "status ไม่ถูกต้อง", "VALIDATION_ERROR")
    return svc.override_status(item_id, body.status, body.reason, user)


# ---------------------------------------------------------------- รีเซ็ตข้อมูลเดโม
class ResetIn(BaseModel):
    days: int = Field(default=28, ge=0, le=90)


@router.post("/reset-demo")
def reset_demo(body: ResetIn, user=Depends(OWNER)):
    """ล้างข้อมูลทั้งหมดแล้วใส่ข้อมูลตัวอย่างชุดสะอาด (ใช้ก่อนเดโม) - ผู้ใช้ทุกคนกลับเป็นบัญชีตัวอย่าง"""
    import seed
    summary = seed.reseed(DSN, body.days)
    hub.emit("demo.reset", {}, ["*"])
    return summary
