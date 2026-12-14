"""ตัวช่วยกลาง: รูปแบบ error ตาม CONTRACT และแปลงข้อมูลเป็น JSON"""
import datetime
from decimal import Decimal

from fastapi import HTTPException


class ApiError(HTTPException):
    """error รูปแบบเดียวกันทั้งระบบ: {"detail": "ข้อความ", "code": "CODE"}"""

    def __init__(self, status, detail, code):
        super().__init__(status_code=status, detail={"detail": detail, "code": code})


def jsonable(o):
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, dict):
        return {k: jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, (datetime.datetime, datetime.date)):
        return o.isoformat()
    return o


def parse_range(date_from, date_to, default_days=28):
    """รับ from/to (YYYY-MM-DD) ไม่ใส่ = ย้อนหลัง default_days วันถึงวันนี้ (เวลาไทย)"""
    tz = datetime.timezone(datetime.timedelta(hours=7))
    today = datetime.datetime.now(tz).date()
    try:
        d_to = datetime.date.fromisoformat(date_to) if date_to else today
        d_from = datetime.date.fromisoformat(date_from) if date_from else d_to - datetime.timedelta(days=default_days - 1)
    except ValueError:
        raise ApiError(400, "รูปแบบวันที่ต้องเป็น YYYY-MM-DD", "VALIDATION_ERROR")
    if d_from > d_to:
        raise ApiError(400, "วันที่เริ่มต้องไม่เกินวันที่สิ้นสุด", "VALIDATION_ERROR")
    return d_from, d_to
