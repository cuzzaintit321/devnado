import contextlib
import pathlib
import sqlite3
import tempfile
import unittest

from backup import backup


class BackupTests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            source = pathlib.Path(directory) / "source.db"
            dest = pathlib.Path(directory) / "backup.db"
            with contextlib.closing(sqlite3.connect(source)) as conn, conn:
                conn.execute("CREATE TABLE sample (value TEXT)")
                conn.execute("INSERT INTO sample VALUES ('ok')")
            backup(source, dest)
            with contextlib.closing(sqlite3.connect(dest)) as conn:
                self.assertEqual(conn.execute("SELECT value FROM sample").fetchone(), ("ok",))
            with self.assertRaises(ValueError):
                backup(source, dest)

    def test_wal_database_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            source = pathlib.Path(directory) / "wal.db"
            dest = pathlib.Path(directory) / "wal-backup.db"
            with contextlib.closing(sqlite3.connect(source)) as conn, conn:
                conn.execute("PRAGMA journal_mode = WAL")
                conn.execute("CREATE TABLE sample (value TEXT)")
                conn.execute("INSERT INTO sample VALUES ('wal-ok')")
            backup(source, dest)
            with contextlib.closing(sqlite3.connect(dest)) as conn:
                self.assertEqual(conn.execute("SELECT value FROM sample").fetchone(), ("wal-ok",))

    def test_missing_source_leaves_no_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            with self.assertRaises(sqlite3.Error):
                backup(root / "missing.db", root / "backup.db")
            self.assertEqual(list(root.iterdir()), [])

    def test_non_regular_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            dir_source = root / "dir.db"
            dir_source.mkdir()
            with self.assertRaises(sqlite3.OperationalError):
                backup(dir_source, root / "backup.db")
            self.assertFalse((root / "backup.db").exists())

    def test_existing_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            dest = root / "backup.db"
            dest.write_bytes(b"existing backup")
            with self.assertRaises(ValueError):
                backup(root / "source.db", dest)
            self.assertEqual(dest.read_bytes(), b"existing backup")

    def test_broken_symlink_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / "source.db"
            with contextlib.closing(sqlite3.connect(source)) as conn, conn:
                conn.execute("CREATE TABLE sample (value TEXT)")
            dest = root / "broken.db"
            dest.symlink_to(root / "nonexistent.db")
            with self.assertRaises(ValueError):
                backup(source, dest)
            self.assertTrue(dest.is_symlink())
