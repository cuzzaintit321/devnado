import threading
import unittest
import urllib.request
import urllib.error
from unittest.mock import patch
from http.server import HTTPServer
from dashboard import Handler

class DashboardTests(unittest.TestCase):
    def test_routes(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:"+str(server.server_port)
            with patch("dashboard.status.main", side_effect=lambda: print('{"database_exists":false,"heartbeat_age_seconds":null,"recent_jobs":[],"daily_requests":0}')):
                with urllib.request.urlopen(base+"/", timeout=5) as response:
                    self.assertIn(b"DevNado Operations", response.read())
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                with urllib.request.urlopen(base+"/health", timeout=5) as response:
                    self.assertIn(b"database_exists", response.read())
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(base+"/missing", timeout=5)
                self.assertEqual(error.exception.code, 404)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
