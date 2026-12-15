from datetime import datetime
import sqlite3
import pytest
from mailbox_monitor.domain import JST
from mailbox_monitor.storage import Store, SCHEMA_VERSION
from mailbox_monitor.auth import ViewerSessions

def now():return datetime(2026,12,16,8,tzinfo=JST)

def test_migration_preserves_legacy_data(tmp_path):
    path=tmp_path/"db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE capture(slot TEXT PRIMARY KEY, received TEXT NOT NULL,digest TEXT NOT NULL,jpeg BLOB,battery INTEGER,rssi INTEGER,occupancy TEXT NOT NULL,reason TEXT NOT NULL)")
        db.execute("INSERT INTO capture VALUES(?,?,?,?,?,?,?,?)",(now().isoformat(),now().isoformat(),"digest",b"jpeg",None,None,"OCCUPIED","old"))
    s=Store(path,now())
    assert s.image(now().isoformat(),now())==b"jpeg"
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==SCHEMA_VERSION
        assert db.execute("SELECT detector_revision FROM capture").fetchone()[0]=="legacy"
    Store(path)
    assert s.image(now().isoformat(),now())==b"jpeg"

def test_failed_migration_rolls_back_ddl(tmp_path):
    path=tmp_path/"db"
    with sqlite3.connect(path) as db:
        # Deliberately invalid preexisting state schema causes final insert to fail.
        db.execute("CREATE TABLE state(id INTEGER PRIMARY KEY)")
    with pytest.raises(sqlite3.OperationalError):
        Store(path,now())
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==0
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()==[("state",)]
        assert [r[1] for r in db.execute("PRAGMA table_info(state)")]==["id"]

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
