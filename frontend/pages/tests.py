"""Migration checks: all roles use real Django templates; table links use FastAPI."""
from unittest.mock import patch

import httpx
from django.template.loader import get_template
from django.test import SimpleTestCase, override_settings


class PageTests(SimpleTestCase):
    def test_all_role_pages_render_with_django(self):
        for path, template in [
            ("/login", "login.html"), ("/front", "front.html"),
            ("/kitchen", "kitchen.html"), ("/owner", "owner.html"),
            ("/order", "order.html"),
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)
                self.assertContains(response, 'name="viewport"')
                self.assertContains(response, '/static/app.js')
                self.assertNotContains(response, "{%")

    def test_owner_tabs_use_django_loop_context(self):
        response = self.client.get("/owner")
        self.assertContains(response, 'data-tab="dash"')
        self.assertContains(response, 'data-tab="settings"')
        self.assertContains(response, 'nav-link active')

    def test_all_templates_compile(self):
        from django.conf import settings
        for path in (settings.BASE_DIR / "templates").glob("*.html"):
            with self.subTest(path=path.name):
                self.assertIsNotNone(get_template(path.name))

    def test_home_and_health(self):
        self.assertRedirects(self.client.get("/"), "/login")
        self.assertEqual(self.client.get("/health/frontend").json()["service"], "django-frontend")

    @override_settings(INTERNAL_API_URL="http://backend:8000")
    @patch("pages.views.httpx.get")
    def test_table_qr_resolves_via_backend(self, get):
        get.return_value = httpx.Response(200, json={"qr_token": "demo-token"},
                                         request=httpx.Request("GET", "http://backend:8000"))
        response = self.client.get("/t/02")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/order?t=demo-token")
        get.assert_called_once_with("http://backend:8000/api/v1/table-entry/02", timeout=5)

    @patch("pages.views.httpx.get")
    def test_unopened_table_shows_message(self, get):
        get.return_value = httpx.Response(404, request=httpx.Request("GET", "http://backend"))
        response = self.client.get("/t/02")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ยังไม่เปิดบิล")

    @patch("pages.views.httpx.get", side_effect=httpx.ConnectError("offline"))
    def test_backend_outage_is_not_an_unopened_table(self, get):
        response = self.client.get("/t/02")
        self.assertEqual(response.status_code, 503)
        self.assertContains(response, "เชื่อมต่อระบบไม่ได้ชั่วคราว", status_code=503)

    def test_only_safe_page_methods_are_allowed(self):
        self.assertEqual(self.client.post("/owner").status_code, 405)
