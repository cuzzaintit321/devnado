import contextlib
import datetime
import io
import json
import os
import pathlib
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import status


class StatusTests(unittest.TestCase):
    def test_missing_database_and_heartbeat(self):
        with tempfile.TemporaryDirectory() as directory:
            report = status.collect_status(pathlib.Path(directory) / "missing.db")
            self.assertFalse(report["database_exists"])
            self.assertIsNone(report["heartbeat_age_seconds"])
            self.assertEqual(report["recent_jobs"], [])
            self.assertEqual(report["daily_requests"], 0)

    def test_directory_database_path_is_not_treated_as_file(self):
        with tempfile.TemporaryDirectory() as directory:
            db_dir = pathlib.Path(directory) / "not-a-file"
            db_dir.mkdir()
            report = status.collect_status(db_dir)
            self.assertFalse(report["database_exists"])

    def test_reports_jobs_budget_and_heartbeat_in_wal_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            db_path = root / "jobs.db"
            heartbeat = root / "heartbeat"
            heartbeat.touch()
            today = datetime.datetime.now(datetime.UTC).date().isoformat()

            with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
                conn.execute("PRAGMA journal_mode = WAL")
                conn.execute("CREATE TABLE jobs (time TEXT, repo TEXT, status TEXT, detail TEXT)")
                conn.execute(
                    "CREATE TABLE budget (day TEXT PRIMARY KEY, requests INTEGER NOT NULL)"
                )
                for index in range(25):
                    conn.execute(
                        "INSERT INTO jobs VALUES (?, ?, ?, ?)",
                        (
                            f"2026-12-23T00:00:{index:02d}+00:00",
                            "sandbox",
                            "dry_run",
                            f"job-{index}",
                        ),
                    )
                conn.execute("INSERT INTO budget VALUES (?, ?)", (today, 4))

            buffer = io.StringIO()
            with (
                patch.dict(os.environ, {"DB": str(db_path)}),
                contextlib.redirect_stdout(buffer),
            ):
                status.main()
            report = json.loads(buffer.getvalue())

            self.assertTrue(report["database_exists"])
            self.assertIsNotNone(report["heartbeat_age_seconds"])
            self.assertGreaterEqual(report["heartbeat_age_seconds"], 0.0)
            self.assertEqual(report["daily_requests"], 4)
            self.assertEqual(len(report["recent_jobs"]), 20)
            self.assertEqual(report["recent_jobs"][0]["detail"], "job-24")
            self.assertEqual(report["recent_jobs"][-1]["detail"], "job-5")
