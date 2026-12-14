"""Smart Order - ระบบบริหารจัดการร้านอาหารตามสั่ง กรณีศึกษาร้านครัวนนท์
FastAPI API + WebSocket + PostgreSQL (หน้าเว็บแสดงผลโดย Django)"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import db
from .auth import session_from_token, user_from_header
from .routers import admin, public, reports, staff
from .util import ApiError
from .ws import hub

log = logging.getLogger("smartorder")


def find_overdue():
    minutes = int(db.get_setting("kitchen_alert_minutes", "20"))
    return db.all_("""SELECT oi.id, oi.item_name, t.table_no, s.type, oi.status,
                             EXTRACT(EPOCH FROM (now()-oi.created_at))::int/60 AS waiting_minutes
                      FROM order_items oi JOIN orders o ON o.id=oi.order_id
                      JOIN table_sessions s ON s.id=o.session_id LEFT JOIN tables t ON t.id=s.table_id
                      WHERE oi.status IN ('pending','cooking')
                        AND oi.created_at < now() - make_interval(mins => %s)""", (minutes,))


async def overdue_loop():
    """ทุก 15 วินาที: แจ้งเตือนรายการที่รอเกินเวลาที่ตั้งไว้ (ค่าเริ่มต้น 20 นาที) ครั้งเดียวต่อรายการ"""
    alerted = set()
    while True:
        await asyncio.sleep(15)
        try:
            rows = await run_in_threadpool(find_overdue)
            now_ids = {r["id"] for r in rows}
            for r in rows:
                if r["id"] not in alerted:
                    hub.emit("item.overdue", {"order_item_id": r["id"], "item_name": r["item_name"],
                                              "table_no": r["table_no"], "type": r["type"],
                                              "waiting_minutes": r["waiting_minutes"]}, ["kitchen", "front"])
            alerted = now_ids
        except Exception:
            log.exception("overdue_loop")


@asynccontextmanager
async def lifespan(app):
    hub.bind(asyncio.get_running_loop())
    db.open_pool()
    task = asyncio.create_task(overdue_loop())
    yield
    task.cancel()
    db.close_pool()


app = FastAPI(title="Smart Order API (ครัวนนท์)", lifespan=lifespan)
from .contracts import build_openapi
app.openapi = lambda: build_openapi(app, [public.router, staff.router, admin.router, reports.router])
# public ต้องมาก่อน staff: /sessions/current ต้องไม่ถูกจับเป็น /sessions/{id}
app.include_router(public.router)
app.include_router(staff.router)
app.include_router(admin.router)
app.include_router(reports.router)


@app.exception_handler(ApiError)
async def api_error_handler(request, exc: ApiError):
    return JSONResponse(exc.detail, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc):
    msgs = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", []) if x not in ("body", "query", "path"))
        msgs.append("%s: %s" % (loc, e.get("msg")))
    return JSONResponse({"detail": "ข้อมูลที่ส่งมาไม่ถูกต้อง (%s)" % "; ".join(msgs),
                         "code": "VALIDATION_ERROR"}, status_code=400)


@app.exception_handler(Exception)
async def unhandled(request, exc):
    log.exception("unhandled")
    return JSONResponse({"detail": "เกิดข้อผิดพลาดภายในระบบ", "code": "INTERNAL_ERROR"}, status_code=500)


# ---------- WebSocket ----------
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket, channel: str = Query(...), token: str = Query("")):
    """kitchen / front ใช้ JWT พนักงาน, session:<id> ใช้ qr_token ของบิลนั้น"""
    ok = False
    try:
        if channel in ("kitchen", "front"):
            user = await run_in_threadpool(user_from_header, "Bearer " + token)
            ok = user["role"] in ("kitchen", "front_staff", "owner")
        elif channel.startswith("session:"):
            sid = int(channel.split(":")[1])
            session = await run_in_threadpool(session_from_token, token)
            ok = session["id"] == sid
    except Exception:
        ok = False
    if not ok:
        await ws.close(code=4401)
        return
    await hub.connect(channel, ws)
    try:
        while True:
            await ws.receive_text()  # รับ ping จากหน้าเว็บเพื่อให้การเชื่อมต่อค้างอยู่
    except WebSocketDisconnect:
        hub.disconnect(channel, ws)
    except Exception:
        hub.disconnect(channel, ws)


@app.get("/health", include_in_schema=False)
async def health():
    await run_in_threadpool(db.one, "SELECT 1")
    return {"ok": True}
