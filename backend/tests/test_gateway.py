"""Integration coverage for Django + FastAPI behind the shared gateway.

Requires the dedicated seeded demo database, like test_flow.py. This opens
one empty demo table session and closes it in cleanup without placing orders.
"""
import os
from urllib.parse import urlsplit

import httpx
import pytest

BASE = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
PUBLIC_HOST = urlsplit(os.environ.get("PUBLIC_BASE_URL") or "http://localhost:8000").netloc


@pytest.mark.parametrize("path", ["/login", "/front", "/kitchen", "/owner", "/order"])
def test_django_pages_through_gateway(path):
    response = httpx.get(BASE + path, headers={"Host": PUBLIC_HOST})
    assert response.status_code == 200
    assert '<meta name="viewport"' in response.text
    assert "/static/app.js" in response.text
    assert "{%" not in response.text


def test_django_and_api_health_are_distinct():
    frontend = httpx.get(BASE + "/health/frontend", headers={"Host": PUBLIC_HOST})
    backend = httpx.get(BASE + "/health")
    assert frontend.status_code == backend.status_code == 200
    assert frontend.json()["service"] == "django-frontend"
    assert backend.json()["ok"] is True
    assert httpx.get(BASE + "/static/app.js").status_code == 200


def test_django_table_redirect_uses_live_fastapi_session():
    with httpx.Client(base_url=BASE, headers={"Host": PUBLIC_HOST}, timeout=10) as client:
        login = client.post("/api/v1/auth/login", json={"username": "front1", "password": "demo1234"})
        assert login.status_code == 200
        staff = {"Authorization": "Bearer " + login.json()["access_token"]}
        tables = client.get("/api/v1/tables", headers=staff).json()
        table = next(t for t in tables if not t["session_id"])
        session = client.post(f"/api/v1/tables/{table['id']}/sessions", headers=staff)
        assert session.status_code == 201
        sid = session.json()["id"]
        try:
            link = client.get(f"/api/v1/sessions/{sid}/link", headers=staff)
            assert link.status_code == 200
            url = link.json()["url"]
            assert urlsplit(url).netloc == PUBLIC_HOST  # proxy preserves address and port
            redirect = client.get(f"/t/{table['table_no']}", follow_redirects=False)
            assert redirect.status_code == 302
            assert redirect.headers["location"] == urlsplit(url).path + "?" + urlsplit(url).query
            customer = client.get(redirect.headers["location"])
            assert customer.status_code == 200
            assert 'name="viewport"' in customer.text
        finally:
            closed = client.post(f"/api/v1/sessions/{sid}/close-empty", headers=staff,
                                 json={"reason": "Django gateway integration test"})
            assert closed.status_code == 200
        message = client.get(f"/t/{table['table_no']}")
        assert message.status_code == 200
        assert "ยังไม่เปิดบิล" in message.text
