import pathlib
import sqlite3
import tempfile
import unittest
from backup import backup

class BackupTests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            source = pathlib.Path(directory)/"source.db"
            dest = pathlib.Path(directory)/"backup.db"
            with sqlite3.connect(source) as conn:
                conn.execute("CREATE TABLE sample (value TEXT)")
                conn.execute("INSERT INTO sample VALUES ('ok')")
            backup(source, dest)
            with sqlite3.connect(dest) as conn:
                self.assertEqual(conn.execute("SELECT value FROM sample").fetchone(), ("ok",))
            with self.assertRaises(ValueError):
                backup(source, dest)
