from datetime import datetime
import sqlite3
import pytest
from mailbox_monitor.domain import JST
from mailbox_monitor.storage import Store, SCHEMA_VERSION
from mailbox_monitor.auth import ViewerSessions

def now():return datetime(2026,12,16,8,tzinfo=JST)

def test_unversioned_legacy_data_is_not_modified(tmp_path):
    path=tmp_path/"db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE capture(slot TEXT PRIMARY KEY, jpeg BLOB)")
        db.execute("INSERT INTO capture VALUES(?,?)",(now().isoformat(),b"jpeg"))
    with pytest.raises(RuntimeError,match="unsupported pre-release"):
        Store(path,now())
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==0
        assert db.execute("SELECT jpeg FROM capture").fetchone()[0]==b"jpeg"
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()==[("capture",)]


def test_future_schema_refused(tmp_path):
    path=tmp_path/"db"
    with sqlite3.connect(path) as db:
        db.execute(f"PRAGMA user_version={SCHEMA_VERSION+1}")
    with pytest.raises(RuntimeError,match="newer"):
        Store(path)

def test_rotation_back_cannot_revive_session(tmp_path):
    path=tmp_path/"db"
    first=ViewerSessions(Store(path),"viewer","a"*32,now)
    token=first.login("viewer","a"*32)
    assert first.valid(token)
    second=ViewerSessions(Store(path),"viewer","b"*32,now)
    assert not first.valid(token)
    assert not second.valid(token)
    third=ViewerSessions(Store(path),"viewer","a"*32,now)
    assert not third.valid(token)
    new=third.login("viewer","a"*32)
    assert third.valid(new)
    assert not second.valid(new)
