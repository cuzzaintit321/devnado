"""Read-only local dashboard. Do not expose directly to the internet."""

import contextlib
import html
import io
import json
import os
import signal
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import status


def _format_heartbeat_age(value):
    """Return a display-safe heartbeat age string."""
    if value is None:
        return "Unavailable"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:.1f}"
    return str(value)


def _render_html(report):
    """Render accessible, HTML-escaped operations status page."""
    jobs = report.get("recent_jobs") or []
    if jobs:
        rows = "".join(
            "<tr>"
            + "".join(
                f"<td>{html.escape(str(job.get(key, '')), quote=True)}</td>"
                for key in ("time", "repo", "status", "detail")
            )
            + "</tr>"
            for job in jobs
        )
    else:
        rows = '<tr><td colspan="4">No recorded jobs yet.</td></tr>'

    daily_requests = html.escape(str(report.get("daily_requests", 0)), quote=True)
    heartbeat_age = html.escape(
        _format_heartbeat_age(report.get("heartbeat_age_seconds")), quote=True
    )

    return (
        "<!doctype html>"
        '<html lang="en">'
        "<head>"
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>DevNado Operations</title>"
        "<style>"
        "body{font:16px/1.5 system-ui,sans-serif;margin:2.5em auto;padding:0 1.25em;"
        "max-width:1100px;color:#111;background:#fff}"
        "h1{margin-bottom:0.75em}"
        ".summary{display:flex;gap:2em;flex-wrap:wrap;margin-bottom:1.5em}"
        "td,th{padding:10px;text-align:left;border-bottom:1px solid #ccc;vertical-align:top}"
        "th{background:#f5f5f5}"
        "table{width:100%;border-collapse:collapse;overflow-wrap:anywhere}"
        "</style>"
        "</head>"
        "<body>"
        "<main>"
        "<h1>DevNado Operations</h1>"
        '<div class="summary">'
        f"<p><strong>Daily requests:</strong> {daily_requests}</p>"
        f"<p><strong>Heartbeat age (seconds):</strong> {heartbeat_age}</p>"
        "</div>"
        "<table>"
        "<thead><tr>"
        '<th scope="col">Time</th>'
        '<th scope="col">Repository</th>'
        '<th scope="col">Status</th>'
        '<th scope="col">Detail</th>'
        "</tr></thead>"
        f"<tbody>{rows}</tbody>"
        "</table>"
        "</main>"
        "</body>"
        "</html>"
    ).encode()


class DashboardServer(ThreadingHTTPServer):
    """Loopback-only threaded HTTP server with bounded worker threads."""

    allow_reuse_address = True
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    """Read-only HTTP request handler for local status and health endpoints."""

    timeout = 5

    def setup(self):
        """Apply socket timeout before reading request data."""
        super().setup()
        self.request.settimeout(self.timeout)

    def version_string(self):
        """Avoid exposing Python or stdlib server version banners."""
        return "DevNado"

    def _send_security_headers(self, content_type, content_length):
        """Send strict response security and caching headers."""
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
        )
        self.send_header("Content-Length", str(content_length))

    def _write_error(self, code, message, send_body=True):
        """Write a generic plain-text error response without stack traces."""
        body = f"{code} {message}\n".encode()
        self.send_response(code, message)
        self._send_security_headers("text/plain; charset=utf-8", len(body))
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def _serve(self, send_body=True):
        """Handle GET and HEAD requests for '/' and '/health'."""
        if self.path not in ("/", "/health"):
            self._write_error(404, "Not Found", send_body=send_body)
            return
        try:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                status.main()
            report = json.loads(buffer.getvalue())
            if self.path == "/health":
                body = json.dumps(
                    {
                        "database_exists": report["database_exists"],
                        "heartbeat_age_seconds": report["heartbeat_age_seconds"],
                    }
                ).encode("utf-8")
                mime = "application/json"
            else:
                body = _render_html(report)
                mime = "text/html; charset=utf-8"
        except (OSError, sqlite3.Error, json.JSONDecodeError, KeyError, TypeError, ValueError):
            self._write_error(503, "Status unavailable", send_body=send_body)
            return

        self.send_response(200)
        self._send_security_headers(mime, len(body))
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def do_GET(self):
        """Serve HTML dashboard or JSON health status."""
        self._serve(send_body=True)

    def do_HEAD(self):
        """Serve headers only for '/' and '/health'."""
        self._serve(send_body=False)


def main():
    """Run the loopback dashboard server until interrupted."""
    raw_port = os.getenv("DASHBOARD_PORT", "8765")
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise SystemExit("Invalid DASHBOARD_PORT") from exc
    if not 1024 <= port <= 65535:
        raise SystemExit("DASHBOARD_PORT must be between 1024 and 65535")

    server = DashboardServer(("127.0.0.1", port), Handler)

    def _stop(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
