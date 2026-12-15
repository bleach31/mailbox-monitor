"""SQLite online backup to a new private file; run with database access."""
import argparse
import os
from pathlib import Path
import sqlite3

def backup(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if source == target or not source.is_file():
        raise ValueError("invalid source or destination")
    # Refuse overwriting any file or existing backup.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    try:
        with sqlite3.connect(source.as_uri()+"?mode=ro", uri=True) as src:
            with sqlite3.connect(target) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("backup integrity failure")
    except BaseException:
        target.unlink(missing_ok=True)
        raise

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("target")
    a=p.parse_args()
    backup(a.source,a.target)
