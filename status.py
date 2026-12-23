"""Local status report; no network access or credentials required."""

import contextlib
import datetime
import json
import os
import pathlib
import sqlite3
import time


def collect_status(db_path=None):
    """Collect local database presence, heartbeat age, recent jobs, and daily request count."""
    db = pathlib.Path(db_path if db_path is not None else os.getenv("DB", "/data/jobs.db"))
    heartbeat = db.with_name("heartbeat")
    db_file = db.resolve() if db.exists() else db
    db_exists = db_file.is_file()
    report = {
        "database_exists": db_exists,
        "heartbeat_age_seconds": None,
        "recent_jobs": [],
        "daily_requests": 0,
    }
    if heartbeat.is_file():
        report["heartbeat_age_seconds"] = max(0.0, time.time() - heartbeat.stat().st_mtime)
    if db_exists:
        uri = f"{db_file.as_uri()}?mode=ro"
        with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=10.0)) as conn:
            conn.execute("PRAGMA busy_timeout = 10000")
            tables = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if "jobs" in tables:
                rows = conn.execute(
                    "SELECT time, repo, status, detail FROM jobs ORDER BY time DESC LIMIT 20"
                )
                report["recent_jobs"] = [
                    dict(zip(("time", "repo", "status", "detail"), row, strict=True))
                    for row in rows
                ]
            if "budget" in tables:
                day = datetime.datetime.now(datetime.UTC).date().isoformat()
                row = conn.execute("SELECT requests FROM budget WHERE day=?", (day,)).fetchone()
                report["daily_requests"] = row[0] if row else 0
    return report


def main():
    """Print the JSON operational status report to stdout."""
    print(json.dumps(collect_status(), indent=2))


if __name__ == "__main__":
    main()
