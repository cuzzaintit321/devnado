"""Read-only local dashboard. Do not expose directly to the internet."""
import html
import io
import contextlib
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import status

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/health"):
            self.send_error(404)
            return
        try:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                status.main()
            report = json.loads(buffer.getvalue())
            if self.path == "/health":
                body = json.dumps({"database_exists": report["database_exists"], "heartbeat_age_seconds": report["heartbeat_age_seconds"]}).encode()
                mime = "application/json"
            else:
                rows = "".join("<tr>" + "".join("<td>"+html.escape(str(job.get(key,"")))+"</td>" for key in ("time","repo","status","detail"))+"</tr>" for job in report["recent_jobs"])
                body = ("<!doctype html><html><meta charset=utf-8><title>DevNado Operations</title><style>body{font:16px system-ui;margin:3em;max-width:1100px}td,th{padding:10px;text-align:left;border-bottom:1px solid #ccc}table{width:100%;overflow-wrap:anywhere}</style><h1>DevNado Operations</h1><p>Daily requests: "+str(report["daily_requests"])+"</p><p>Heartbeat age (seconds): "+str(report["heartbeat_age_seconds"])+"</p><table><tr><th>Time</th><th>Repository</th><th>Status</th><th>Detail</th></tr>"+rows+"</table></html>").encode()
                mime = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            self.send_error(503, "Status unavailable")

if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
