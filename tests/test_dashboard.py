import json
import sqlite3
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from unittest.mock import patch

from dashboard import Handler


class QuietHandler(Handler):
    def log_message(self, format, *args):
        """Suppress HTTP access logs during unit tests."""


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def test_routes_and_security_headers(self):
        payload = json.dumps(
            {
                "database_exists": False,
                "heartbeat_age_seconds": None,
                "recent_jobs": [],
                "daily_requests": 0,
            }
        )
        with patch("dashboard.status.main", side_effect=lambda: print(payload)):
            with urllib.request.urlopen(f"{self.base}/", timeout=5) as response:
                body = response.read()
                self.assertIn(b"DevNado Operations", body)
                self.assertIn(b"No recorded jobs yet.", body)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(response.headers["X-Frame-Options"], "DENY")
                self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
                self.assertEqual(response.headers["Cross-Origin-Resource-Policy"], "same-origin")
                self.assertEqual(response.headers["Server"], "DevNado")
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])

            with urllib.request.urlopen(f"{self.base}/health", timeout=5) as response:
                health = json.loads(response.read().decode())
                self.assertEqual(health["database_exists"], False)
                self.assertIsNone(health["heartbeat_age_seconds"])

            head_req = urllib.request.Request(f"{self.base}/health", method="HEAD")
            with urllib.request.urlopen(head_req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), b"")
                self.assertGreater(int(response.headers["Content-Length"]), 0)

            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(f"{self.base}/missing", timeout=5)
            try:
                self.assertEqual(error.exception.code, 404)
                self.assertEqual(error.exception.headers["X-Content-Type-Options"], "nosniff")
            finally:
                error.exception.close()

    def test_html_escaping_prevents_xss(self):
        payload = json.dumps(
            {
                "database_exists": True,
                "heartbeat_age_seconds": "<svg onload=alert(1)>",
                "recent_jobs": [
                    {
                        "time": "2026-12-23T00:00:00Z",
                        "repo": "<script>alert(1)</script>",
                        "status": "error",
                        "detail": '"><img src=x onerror=alert(2)>',
                    }
                ],
                "daily_requests": "<b>5</b>",
            }
        )
        with (
            patch("dashboard.status.main", side_effect=lambda: print(payload)),
            urllib.request.urlopen(f"{self.base}/", timeout=5) as response,
        ):
            html_text = response.read().decode()
        self.assertNotIn("<script>", html_text)
        self.assertNotIn("<svg", html_text)
        self.assertNotIn("<img", html_text)
        self.assertNotIn("<b>5</b>", html_text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_text)
        self.assertIn("&lt;svg onload=alert(1)&gt;", html_text)

    def test_error_response_hides_internal_details(self):
        with (
            patch("dashboard.status.main", side_effect=sqlite3.OperationalError("secret db path")),
            self.assertRaises(urllib.error.HTTPError) as error,
        ):
            urllib.request.urlopen(f"{self.base}/health", timeout=5)
        try:
            self.assertEqual(error.exception.code, 503)
            body = error.exception.read().decode()
            self.assertIn("Status unavailable", body)
            self.assertNotIn("secret db path", body)
            self.assertNotIn("Traceback", body)
        finally:
            error.exception.close()
