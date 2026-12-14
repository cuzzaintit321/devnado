"""Local status report; no network access or credentials required."""
import json
import os
import pathlib
import sqlite3
import datetime

def main():
    db = pathlib.Path(os.getenv("DB", "/data/jobs.db"))
    heartbeat = db.with_name("heartbeat")
    report = {"database_exists": db.exists(), "heartbeat_age_seconds": None, "recent_jobs": [], "daily_requests": 0}
    if heartbeat.exists():
        report["heartbeat_age_seconds"] = max(0, datetime.datetime.now().timestamp() - heartbeat.stat().st_mtime)
    if db.exists():
        with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "jobs" in tables:
                report["recent_jobs"] = [dict(zip(("time","repo","status","detail"), row)) for row in conn.execute("SELECT time,repo,status,detail FROM jobs ORDER BY time DESC LIMIT 20")]
            if "budget" in tables:
                day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
                row = conn.execute("SELECT requests FROM budget WHERE day=?", (day,)).fetchone()
                report["daily_requests"] = row[0] if row else 0
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
