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
    client = TestClient(app)
    endpoint = "/mailbox/api/v1/captures"
    image = BytesIO()
    Image.new("RGB",(64,64)).save(image,"JPEG")
    body = image.getvalue()
    headers = {"Authorization":"Bearer "+"d"*32,"Content-Type":"image/jpeg","X-Capture-Slot":slot_key(dt(8))}
    assert client.post(endpoint,content=body).status_code == 401
    assert client.get("/mailbox/").status_code == 401
    assert client.post(endpoint,content=b"bad",headers=headers).status_code == 422
    assert client.post(endpoint,content=body,headers=headers).json()["status"] == "accepted"
    assert client.post(endpoint,content=body,headers=headers).json()["status"] == "duplicate"
    assert client.post(endpoint,content=body+b"extra",headers=headers).status_code == 409
    assert client.get("/mailbox/",auth=("viewer","v"*32)).status_code == 200
    path = "/mailbox/images/"+slot_key(dt(8))
    assert client.get(path).status_code == 401
    assert client.get(path,auth=("viewer","v"*32)).headers["content-type"] == "image/jpeg"
    assert s.snapshot()[0]["occupancy"] == "UNKNOWN"
