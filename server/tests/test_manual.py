from datetime import datetime, timedelta
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from mailbox_monitor.domain import JST
from mailbox_monitor.main import create_app
from mailbox_monitor.storage import Store

def test_manual_capture_isolated(tmp_path):
    now = datetime(2026,12,16,9,30,tzinfo=JST)
    store = Store(tmp_path/"db", now.replace(hour=8, minute=0))
    app = create_app(store, "d"*32, "p"*32, clock=lambda: now)
    jpeg = BytesIO()
    Image.new("RGB",(32,32),"red").save(jpeg,"JPEG")
    data = jpeg.getvalue()
    state = store.snapshot()
    with TestClient(app, base_url="https://testserver") as client:
        path = "/mailbox/api/v1/captures"
        headers = {"Authorization":"Bearer "+"d"*32,"Content-Type":"image/jpeg","X-Capture-Mode":"manual","X-Battery-Mv":"3900","X-Rssi":"-50"}
        assert client.post(path,content=data,headers={**headers,"Authorization":"Bearer wrong"}).status_code == 401
        assert client.post(path,content=b"invalid",headers=headers).status_code == 422
        assert client.post(path,content=data,headers={**headers,"X-Capture-Slot":"2026-12-16T08:00:00+09:00"}).status_code == 422
        assert client.post(path,content=data,headers=headers).json() == {"status":"accepted"}
        assert store.snapshot()[1] == state[1] == []
        assert store.latest_manual(now)["battery"] == 3900
        assert client.get("/mailbox/images/manual").status_code == 401
        assert client.post("/mailbox/login",data={"user":"viewer","password":"p"*32},headers={"Origin":"https://testserver"},follow_redirects=False).status_code == 303
        assert "手動撮影（テスト）" in client.get("/mailbox/").text
        assert client.get("/mailbox/images/manual").status_code == 200
    assert store.image("manual",now+timedelta(days=31)) is None
    store.retain(now+timedelta(days=31))
    assert store.latest_manual(now) is None

def test_manual_does_not_touch_state(tmp_path):
    now = datetime(2026,12,16,9,30,tzinfo=JST)
    store = Store(tmp_path/"db",now.replace(hour=8,minute=0))
    before = store.snapshot()
    store.ingest_manual(now,"test",b"jpeg",3900,-50)
    # Manual photos update battery health only, not scheduled state/history.
    before[0]["battery_health"]="NORMAL"
    assert store.snapshot() == before
    assert store.pending() is None
