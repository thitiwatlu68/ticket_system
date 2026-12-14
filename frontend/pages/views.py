"""Render responsive pages and resolve table QR via the FastAPI service."""
import logging
from urllib.parse import quote

import httpx
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

log = logging.getLogger(__name__)
OWNER_TABS = [
    ("dash", "graph-up", "แดชบอร์ด"), ("orders", "list-task", "ออเดอร์"),
    ("menu", "journal-text", "เมนู"), ("tables", "grid-3x3-gap", "โต๊ะ/QR"),
    ("users", "people", "ผู้ใช้/สิทธิ์"), ("expenses", "wallet2", "ค่าใช้จ่าย"),
    ("ings", "basket3", "วัตถุดิบ"), ("settings", "gear", "ตั้งค่า"),
]


@require_GET
def home(request):
    return redirect("login")


@require_GET
def login(request):
    return render(request, "login.html", {"title": "เข้าสู่ระบบ"})


@require_GET
def front(request):
    return render(request, "front.html", {"title": "หน้าร้าน"})


@require_GET
def kitchen(request):
    return render(request, "kitchen.html", {"title": "ครัว"})


@require_GET
def owner(request):
    return render(request, "owner.html", {"title": "เจ้าของร้าน", "owner_tabs": OWNER_TABS})


@require_GET
def order(request):
    return render(request, "order.html", {"title": "สั่งอาหาร"})


@require_GET
def table_entry(request, table_no):
    try:
        response = httpx.get(
            f"{settings.INTERNAL_API_URL}/api/v1/table-entry/{quote(table_no, safe='')}",
            timeout=5,
        )
        response.raise_for_status()
        token = response.json().get("qr_token")
        if token:
            return redirect("/order?t=" + quote(token, safe=""))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code != 404:
            log.warning("Table API returned %s", exc.response.status_code)
            return unavailable(request)
    except (httpx.RequestError, ValueError):
        log.warning("Table API unavailable")
        return unavailable(request)
    return render(request, "message.html", {
        "title": "ยังไม่เปิดบิล",
        "message": f"โต๊ะ {table_no} ยังไม่ได้เปิดบิล กรุณาแจ้งพนักงานเพื่อเปิดโต๊ะก่อนสั่งอาหาร",
    })


def unavailable(request):
    return render(request, "message.html", {
        "title": "เชื่อมต่อระบบไม่ได้ชั่วคราว",
        "message": "กรุณาลองใหม่อีกครั้ง หรือแจ้งพนักงาน",
    }, status=503)


@require_GET
def health(request):
    return JsonResponse({"ok": True, "service": "django-frontend"})
