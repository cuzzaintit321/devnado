"""Create a consistent online backup of the worker database."""
import argparse
import os
import pathlib
import sqlite3
import tempfile
from contextlib import closing

def backup(source, destination):
    source = pathlib.Path(source).resolve()
    destination = pathlib.Path(destination).resolve()
    if source == destination or destination.exists():
        raise ValueError("Destination must be a new file")
    if not source.is_file():
        raise sqlite3.OperationalError("Backup source must be an existing regular file")
    fd, temp = tempfile.mkstemp(dir=destination.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True)) as src, closing(sqlite3.connect(temp)) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Backup integrity check failed")
        with open(temp, 'rb') as snapshot:
            os.fsync(snapshot.fileno())
        os.link(temp, destination)
        directory_fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        os.unlink(temp)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination")
    args = parser.parse_args()
    backup(os.getenv("DB", "/data/jobs.db"), args.destination)
