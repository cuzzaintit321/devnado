"""Create a consistent online backup of the worker database."""

import argparse
import os
import pathlib
import sqlite3
import tempfile
from contextlib import closing, suppress


def backup(source, destination):
    """Create an integrity-checked, fsynced SQLite snapshot at a new destination path."""
    source = pathlib.Path(source).resolve()
    destination_raw = pathlib.Path(destination)
    destination = destination_raw.resolve()
    if source == destination or destination_raw.is_symlink() or destination.exists():
        raise ValueError("Destination must be a new file")
    if not destination.parent.is_dir():
        raise ValueError("Destination directory does not exist")
    if not source.is_file():
        raise sqlite3.OperationalError("Backup source must be an existing regular file")

    fd, temp = tempfile.mkstemp(dir=destination.parent)
    os.close(fd)
    try:
        src_uri = f"{source.as_uri()}?mode=ro"
        with (
            closing(sqlite3.connect(src_uri, uri=True, timeout=30.0)) as src,
            closing(sqlite3.connect(temp, timeout=30.0)) as dst,
        ):
            src.execute("PRAGMA busy_timeout = 30000")
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Backup integrity check failed")
        with open(temp, "rb") as snapshot:
            os.fsync(snapshot.fileno())
        os.link(temp, destination)
        directory_fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temp)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create an atomic SQLite backup snapshot.")
    parser.add_argument("destination", help="Path for the new backup database file")
    args = parser.parse_args()
    backup(os.getenv("DB", "/data/jobs.db"), args.destination)
