"""Create a consistent online backup of the worker database."""
import argparse
import os
import pathlib
import sqlite3
import tempfile

def backup(source, destination):
    source = pathlib.Path(source).resolve()
    destination = pathlib.Path(destination).resolve()
    if source == destination or destination.exists():
        raise ValueError("Destination must be a new file")
    fd, temp = tempfile.mkstemp(dir=destination.parent)
    os.close(fd)
    try:
        with sqlite3.connect(source.as_uri()+"?mode=ro", uri=True) as src, sqlite3.connect(temp) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Backup integrity check failed")
        os.link(temp, destination)
    finally:
        os.unlink(temp)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination")
    args = parser.parse_args()
    backup(os.getenv("DB", "/data/jobs.db"), args.destination)
