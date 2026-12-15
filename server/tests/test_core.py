from datetime import datetime, timedelta
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from mailbox_monitor.domain import JST, next_slot, due_slots, slot_key, transition
from mailbox_monitor.main import create_app
from mailbox_monitor.storage import Store

def dt(h, m=0):
    return datetime(2026, 12, 15, h, m, tzinfo=JST)

def test_schedule():
    assert next_slot(dt(20)).hour == 21
    assert next_slot(dt(21)).date().day == 16
    assert next_slot(dt(21)).hour == 8
    assert due_slots(dt(21,4), dt(20)) == [dt(20)]
    assert due_slots(dt(21,5), dt(20)) == [dt(20),dt(21)]

def test_unknown_preserves_known():
    assert transition("OCCUPIED","OCCUPIED","UNKNOWN") == ("OCCUPIED","unknown")
    assert transition("UNKNOWN","OCCUPIED","OCCUPIED") == ("OCCUPIED",None)

def test_monitor_persistence(tmp_path):
    path = tmp_path / "db"
    s = Store(path,dt(8))
    s.monitor(dt(10,5))
    assert s.snapshot()[0]["health"] == "OFFLINE"
    s = Store(path,dt(12))
    s.monitor(dt(12,5))
    assert s.pending()["event"] == "offline"
    s.mark_sent(s.pending()["id"])
    assert s.pending() is None
    s.ingest(dt(14),dt(14),"hash",b"x",None,None,"UNKNOWN","test")
    assert s.snapshot()[0]["health"] == "NORMAL"
    assert s.pending()["event"] == "recovered"

def test_authenticated_ingestion(tmp_path):
    clock = lambda: dt(8,1)
    s = Store(tmp_path/"db",dt(8))
    app = create_app(s,"d"*32,"v"*32,clock=clock)
    client = TestClient(app, base_url="https://testserver", follow_redirects=False)
    endpoint = "/mailbox/api/v1/captures"
    image = BytesIO()
    Image.new("RGB",(64,64)).save(image,"JPEG")
    body = image.getvalue()
    headers = {"Authorization":"Bearer "+"d"*32,"Content-Type":"image/jpeg","X-Capture-Slot":slot_key(dt(8))}
    assert client.post(endpoint,content=body).status_code == 401
    assert client.get("/mailbox/").status_code == 303
    assert client.post(endpoint,content=b"bad",headers=headers).status_code == 422
    assert client.post(endpoint,content=body,headers=headers).json()["status"] == "accepted"
    assert client.post(endpoint,content=body,headers=headers).json()["status"] == "duplicate"
    assert client.post(endpoint,content=body+b"extra",headers=headers).status_code == 409
    path = "/mailbox/images/"+slot_key(dt(8))
    assert client.get(path).status_code == 401
    login = client.post("/mailbox/login", data={"user":"viewer","password":"v"*32},headers={"Origin":"https://testserver"})
    assert login.status_code == 303
    dashboard = client.get("/mailbox/")
    assert dashboard.status_code == 200
    assert "自動判定は未校正" in dashboard.text and "判定不能" in dashboard.text
    assert "detector_not_calibrated" not in dashboard.text
    assert "2026/12/15 08:00" in dashboard.text and "2026/12/15 10:00" in dashboard.text
    assert client.get(path).headers["content-type"] == "image/jpeg"
    assert s.snapshot()[0]["occupancy"] == "UNKNOWN"


def test_schedule_boundary_and_night(tmp_path):
    from mailbox_monitor.domain import accepts, health_at
    assert accepts(dt(8), dt(8))
    assert not accepts(dt(8), dt(8,5))
    s = Store(tmp_path/"db", dt(20))
    s.ingest(dt(20),dt(20),"a",b"x",None,None,"UNKNOWN","test")
    s.ingest(dt(21),dt(21),"b",b"x",None,None,"UNKNOWN","test")
    tomorrow = dt(8)+timedelta(days=1)
    s.monitor(tomorrow-timedelta(minutes=1))
    assert s.snapshot()[0]["health"] == "NORMAL"
    s.monitor(tomorrow+timedelta(minutes=5))
    assert s.snapshot()[0]["health"] == "DEGRADED"
    s.monitor(tomorrow+timedelta(hours=2,minutes=5))
    assert s.snapshot()[0]["health"] == "OFFLINE"

def test_explicit_enrollment(tmp_path):
    path = tmp_path/"db"
    s = Store(path)
    s.monitor(dt(21,5))
    assert s.snapshot()[0]["health"] == "UNKNOWN"
    assert s.pending() is None
    s = Store(path,dt(20))
    s.monitor(dt(21,5))
    assert s.pending()["event"] == "offline"
    s = Store(path,dt(21))
    assert s.snapshot()[0]["activated"] == slot_key(dt(20))

def test_retention_and_stale(tmp_path):
    s = Store(tmp_path/"db",dt(8))
    s.ingest(dt(10),dt(10),"a",b"x",None,None,"UNKNOWN","test")
    assert s.ingest(dt(8),dt(8),"b",b"x",None,None,"EMPTY","test") == "stale"
    assert s.image(slot_key(dt(10)),dt(10)+timedelta(days=30)) == b"x"
    assert s.image(slot_key(dt(10)),dt(10)+timedelta(days=31)) is None
    s.retain(dt(10)+timedelta(days=31))
    assert s.snapshot()[1][0]["has_image"] == 0
    s.retain(dt(10)+timedelta(days=366))
    assert not s.snapshot()[1]

def test_api_rejects_cross_role_and_bad_metadata(tmp_path):
    s = Store(tmp_path/"db",dt(8))
    client = TestClient(create_app(s,"d"*32,"v"*32,clock=lambda:dt(8,1)),base_url="https://testserver",follow_redirects=False)
    endpoint = "/mailbox/api/v1/captures"
    headers = {"Authorization":"Bearer "+"d"*32,"Content-Type":"image/jpeg","X-Capture-Slot":slot_key(dt(8))}
    assert client.get("/mailbox/",headers={"Authorization":headers["Authorization"]}).status_code == 303
    assert client.post(endpoint,content=b"x",auth=("viewer","v"*32)).status_code == 401
    assert client.post(endpoint,content=b"x"*524289,headers=headers).status_code == 413
    assert client.post(endpoint,content=b"x",headers={**headers,"X-Rssi":"1"}).status_code == 422
    client.post("/mailbox/login",data={"user":"viewer","password":"v"*32},headers={"Origin":"https://testserver"})
    assert client.post(endpoint,content=b"x").status_code == 401
    response = client.get("/mailbox/")
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_sessions_csrf_expiry_revocation(tmp_path):
    from mailbox_monitor.auth import COOKIE
    now = [dt(8)]
    client = TestClient(create_app(Store(tmp_path/"db"),"d"*32,"v"*32,clock=lambda:now[0]),
                        base_url="https://testserver", follow_redirects=False)
    data = {"user":"viewer","password":"v"*32}
    origin = {"Origin":"https://testserver"}
    assert client.get("/mailbox/login").headers["Referrer-Policy"] == "same-origin"
    assert client.post("/mailbox/login",data=data).status_code == 403
    assert client.post("/mailbox/login",data=data,headers={"Origin":"null"}).status_code == 403
    assert client.post("/mailbox/login",data=data,headers={"Origin":"https://evil.invalid"}).status_code == 403
    assert client.post("/mailbox/login",data={**data,"password":"wrong"},headers=origin).status_code == 401
    response = client.post("/mailbox/login",data=data,headers=origin)
    assert response.status_code == 303
    cookie = response.headers["set-cookie"].lower()
    assert all(x in cookie for x in ("secure","httponly","samesite=strict","path=/mailbox/"))
    old = client.cookies[COOKIE]
    assert client.get("/mailbox/").status_code == 200
    assert client.get("/mailbox/").headers["Referrer-Policy"] == "same-origin"
    assert client.post("/mailbox/logout").status_code == 403
    assert client.post("/mailbox/logout",headers={"Origin":"null"}).status_code == 403
    assert client.post("/mailbox/logout",headers={"Origin":"https://evil.invalid"}).status_code == 403
    assert client.get("/mailbox/").status_code == 200
    assert client.post("/mailbox/logout",headers=origin).status_code == 303
    client.cookies.set(COOKIE,old,path="/mailbox/",domain="testserver.local")
    assert client.get("/mailbox/").status_code == 303
    client.cookies.clear()
    client.post("/mailbox/login",data=data,headers=origin)
    now[0] += timedelta(hours=12)
    assert client.get("/mailbox/").status_code == 303


def test_credential_rotation_and_dashboard(tmp_path):
    from mailbox_monitor.auth import ViewerSessions
    s = Store(tmp_path/"db",dt(8))
    first = ViewerSessions(s,"viewer","v"*32,lambda:dt(8))
    token = first.login("viewer","v"*32)
    assert first.valid(token)
    rotated = ViewerSessions(s,"viewer","w"*32,lambda:dt(8))
    assert not rotated.valid(token)
    client = TestClient(create_app(s,"d"*32,"w"*32,clock=lambda:dt(10,5)),
                        base_url="https://testserver",follow_redirects=False)
    assert client.post("/mailbox/login",data={"user":"viewer","password":"w"*32},
                       headers={"Origin":"https://testserver"}).status_code == 303
    response = client.get("/mailbox/")
    assert response.status_code == 200
    assert "08:00" in response.text and "21:00" in response.text and "未着" in response.text
    assert "まだ写真が届いていません" in response.text
    assert client.get("/mailbox/?page=0").status_code == 400
    assert client.get("/mailbox/?page=2").status_code == 200


def test_dashboard_reasons_and_overnight_time(tmp_path):
    from mailbox_monitor.dashboard import render_dashboard

    store = Store(tmp_path / "db", dt(8))
    def render(now):
        return render_dashboard(*store.dashboard(now, 1), now, 1)

    store.ingest(dt(20), dt(20), "a", b"x", None, None, "UNKNOWN", "too_dark")
    assert "暗すぎる" in render(dt(20))
    store.ingest(dt(21), dt(21), "b", b"y", None, None, "UNKNOWN", "<legacy>")
    night = render(dt(21))
    assert "2026/12/16 08:00" in night
    assert "&lt;legacy&gt;" in night and "<legacy>" not in night
    assert "保存期間は30日" in render(dt(21) + timedelta(days=31))


def test_outbox_backoff_and_restart(tmp_path):
    import pytest
    from mailbox_monitor.delivery import deliver_one
    path=tmp_path/"db"
    store=Store(path,dt(8))
    # Two independent notification types: backoff must not block later events.
    with store.tx() as db:
        store.enqueue(db,"arrival",dt(8).isoformat())
        store.enqueue(db,"low_battery",dt(10).isoformat())
    now=[dt(12)]
    def fail(item):
        raise OSError("offline")
    with pytest.raises(OSError):
        deliver_one(store,fail,lambda:now[0])
    store=Store(path)
    sent=[]
    assert deliver_one(store,lambda item: sent.append(item["event"]),lambda:now[0])
    assert sent==["low_battery"]
    assert not deliver_one(store,lambda item:None,lambda:now[0])
    now[0]+=timedelta(seconds=60)
    with pytest.raises(OSError):
        deliver_one(store,fail,lambda:now[0])
    assert store.pending()["attempts"]==2
    now[0]+=timedelta(seconds=119)
    assert not deliver_one(store,lambda item:None,lambda:now[0])
    now[0]+=timedelta(seconds=1)
    assert deliver_one(store,lambda item:sent.append(item["event"]),lambda:now[0])
    assert sent==["low_battery","arrival"]
    assert store.pending() is None


def test_recovery_cancels_deferred_offline_across_restart(tmp_path):
    import pytest
    from mailbox_monitor.delivery import deliver_one
    path=tmp_path/"db"
    store=Store(path,dt(8))
    store.monitor(dt(10,5))
    def fail(item):
        assert item["event"]=="offline"
        raise OSError("network down")
    with pytest.raises(OSError):
        deliver_one(store,fail,lambda:dt(10,5))
    store.ingest(dt(12),dt(12),"digest",b"x",None,None,"UNKNOWN","test")
    store=Store(path)
    sent=[]
    assert deliver_one(store,lambda item:sent.append(item["event"]),lambda:dt(12))
    assert not deliver_one(store,lambda item:sent.append(item["event"]),lambda:dt(12,5))
    assert sent==["recovered"]
    with store.tx() as db:
        old=db.execute("SELECT sent,cancelled,attempts FROM outbox WHERE event='offline'").fetchone()
        assert tuple(old)==(0,1,1)
    # A new outage must still notify normally.
    store.monitor(dt(16,5))
    assert deliver_one(store,lambda item:sent.append(item["event"]),lambda:dt(16,5))
    assert sent==["recovered","offline"]


def test_existing_outbox_migration_cancels_only_old_outage(tmp_path):
    path=tmp_path/"db"
    store=Store(path,dt(8))
    with store.tx() as db:
        store.enqueue(db,"offline",dt(10).isoformat())
        store.enqueue(db,"recovered",dt(12).isoformat())
        store.enqueue(db,"offline",dt(16).isoformat())
        # Emulate the pre-fix schema, with both outages unsent.
        db.execute("ALTER TABLE outbox DROP COLUMN cancelled")
        db.execute("PRAGMA user_version=1")
    store=Store(path)
    assert store.pending()["event"]=="recovered"
    store.mark_sent(store.pending()["id"])
    assert store.pending()["slot"]==dt(16).isoformat()
    with store.tx() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==2
    with store.tx() as db:
        rows=db.execute("SELECT cancelled FROM outbox WHERE event='offline' ORDER BY id").fetchall()
        assert [r[0] for r in rows]==[1,0]


def test_recovery_during_failed_send_does_not_requeue(tmp_path):
    import pytest
    from mailbox_monitor.delivery import deliver_one
    store=Store(tmp_path/"db",dt(8))
    store.monitor(dt(10,5))
    def fail(item):
        store.ingest(dt(12),dt(12),"digest",b"x",None,None,"UNKNOWN","test")
        raise OSError("network down")
    with pytest.raises(OSError):
        deliver_one(store,fail,lambda:dt(12))
    assert store.pending()["event"]=="recovered"
    store.mark_sent(store.pending()["id"])
    assert store.pending() is None


def test_notification_dashboard_url_derived_from_public_origin(tmp_path, monkeypatch):
    from mailbox_monitor import main
    monkeypatch.setenv("DEVICE_TOKEN", "d" * 32)
    monkeypatch.setenv("VIEWER_PASSWORD", "v" * 32)
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://mailbox.example.invalid")
    monkeypatch.setenv("NTFY_URL", "https://ntfy.example.invalid/mailbox-events")
    monkeypatch.setenv("NTFY_TOKEN", "test-token")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "db"))
    for name in ("DASHBOARD_URL", "MONITOR_START_SLOT", "CALIBRATION_DIR", "BATTERY_CURVE"):
        monkeypatch.delenv(name, raising=False)
    calls = []
    def fake_notifier(url, token, dashboard):
        calls.append((url, token, dashboard))
        return None
    monkeypatch.setattr(main, "notifier", fake_notifier)
    main.from_env()
    assert calls == [("https://ntfy.example.invalid/mailbox-events", "test-token",
                      "https://mailbox.example.invalid/mailbox/")]
    monkeypatch.setenv("DASHBOARD_URL", "https://obsolete.example.invalid/")
    main.from_env()
    assert calls[1] == calls[0]
