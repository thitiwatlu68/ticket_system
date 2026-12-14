"""ล็อกอินพนักงาน (JWT + bcrypt), ตรวจสิทธิ์ตามบทบาท (RBAC) และตรวจ QR token ของลูกค้า"""
import os
import time

import bcrypt
import jwt
from fastapi import Depends, Header

from .db import one
from .util import ApiError

SECRET = os.environ.get("JWT_SECRET", "dev-secret-change-me")
ALGO = "HS256"
TTL = 12 * 3600


def make_token(user):
    return jwt.encode({"sub": str(user["id"]), "username": user["username"], "role": user["role"],
                       "exp": int(time.time()) + TTL}, SECRET, ALGO)


def decode_token(token):
    try:
        return jwt.decode(token, SECRET, algorithms=[ALGO])
    except jwt.PyJWTError:
        raise ApiError(401, "token ไม่ถูกต้องหรือหมดอายุ", "UNAUTHORIZED")


def hash_password(pw):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=10)).decode()


def verify_login(username, password):
    u = one("SELECT * FROM users WHERE username=%s AND is_active", (username,))
    if not u or not bcrypt.checkpw(password.encode(), u["password_hash"].encode()):
        raise ApiError(401, "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง", "BAD_CREDENTIALS")
    return u


def user_from_header(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, "ต้องเข้าสู่ระบบ", "UNAUTHORIZED")
    p = decode_token(authorization[7:])
    u = one("SELECT id, username, role, is_active FROM users WHERE id=%s", (int(p["sub"]),))
    if not u or not u["is_active"]:
        raise ApiError(401, "บัญชีนี้ถูกปิดใช้งาน", "UNAUTHORIZED")
    return {"id": u["id"], "username": u["username"], "role": u["role"]}


def current_user(authorization: str = Header(default="")):
    return user_from_header(authorization)


def require_roles(*roles):
    def dep(user=Depends(current_user)):
        if user["role"] not in roles:
            raise ApiError(403, "ไม่มีสิทธิ์ทำรายการนี้", "FORBIDDEN")
        return user
    return dep


def session_from_token(token):
    s = one("SELECT * FROM table_sessions WHERE qr_token=%s AND status <> 'closed'", (token or "",))
    if not s:
        raise ApiError(401, "QR ไม่ถูกต้องหรือบิลปิดแล้ว", "BAD_SESSION_TOKEN")
    return s


def customer_session(x_session_token: str = Header(default="")):
    return session_from_token(x_session_token)


def actor(authorization="", x_session_token=""):
    """ผู้เรียกเป็นลูกค้า (X-Session-Token) หรือพนักงาน (Bearer)"""
    if x_session_token:
        return {"kind": "customer", "session": session_from_token(x_session_token)}
    return {"kind": "staff", "user": user_from_header(authorization)}
