from datetime import datetime,timedelta
from io import BytesIO
from urllib.parse import quote
from PIL import Image
from fastapi.testclient import TestClient
from mailbox_monitor.domain import JST, slot_key
from mailbox_monitor.imaging import validate_jpeg
from mailbox_monitor.main import create_app
from mailbox_monitor.storage import Store
from mailbox_monitor.observation import red_profile,difference_percent

def photo(changed=False):
    im=Image.new("RGB",(64,48),(45,5,3))
    im.paste((100,10,5),(0,0,32,24))
    if changed:
        im.paste((220,10,5),(32,24,64,48))
    b=BytesIO()
    im.save(b,"JPEG",quality=95)
    return validate_jpeg(b.getvalue())

def test_reference_observation(tmp_path):
    t=datetime(2026,12,16,14,tzinfo=JST)
    now=[t+timedelta(hours=2)]
    store=Store(tmp_path/"db",t)
    original=photo()
    store.ingest(t,t,"first",original,4010,-89,"UNKNOWN","test")
    store.ingest(now[0],now[0],"second",photo(True),4000,-89,"UNKNOWN","test")
    app=create_app(store,"d"*32,"p"*32,clock=lambda:now[0])
    key=quote(slot_key(t),safe="")
    path="/mailbox/reference/set/"+key
    origin={"Origin":"https://testserver"}
    with TestClient(app,base_url="https://testserver") as client:
        assert client.post(path,headers=origin).status_code==401
        assert client.post("/mailbox/login",data={"user":"viewer","password":"p"*32},headers=origin,follow_redirects=False).status_code==303
        assert client.post(path).status_code==403
        assert client.post(path,data={"revision":"none"},headers=origin).status_code==422
        assert client.post(path,data={"revision":"none","confirm":"yes"},headers=origin,follow_redirects=False).status_code==303
        assert client.get("/mailbox/images/reference").content==original
        assert client.get("/mailbox/images/reference?view=bright").status_code==200
        state,_,_,_,_=store.dashboard(now[0],1)
        assert state["observation"]["scores"][slot_key(t)]==0
        assert state["observation"]["scores"][slot_key(now[0])]>0
        assert "差分率" in client.get("/mailbox/").text
        assert store.pending() is None
        now[0]+=timedelta(days=31)
        store.retain(now[0])
        assert store.image(slot_key(t),now[0]) is None
        assert Store(tmp_path/"db").image("reference",now[0])==original
    # Session expires after clock advances; re-authenticate before clearing.
    with TestClient(app,base_url="https://testserver") as client:
        assert client.post("/mailbox/login",data={"user":"viewer","password":"p"*32},headers=origin,follow_redirects=False).status_code==303
        revision=store.dashboard(now[0],1)[0]["observation"]["revision"]
        form={"revision":revision,"confirm":"yes"}
        assert client.post(path,data=form,headers=origin).status_code==422
        assert client.post("/mailbox/reference/clear",data=form,headers=origin,follow_redirects=False).status_code==303
        assert client.get("/mailbox/images/reference").status_code==404

def test_difference():
    p=red_profile(photo())
    assert difference_percent(p,p)==0
    assert difference_percent(p,red_profile(photo(True)))>0
    assert difference_percent(p,None) is None

def test_notifications_enabled_only_after_configuration(tmp_path):
    from mailbox_monitor.detector import UncalibratedDetector
    t=datetime(2026,12,16,8,tzinfo=JST)
    store=Store(tmp_path/"db",t)
    empty, occupied=photo(),photo(True)
    detector=UncalibratedDetector()
    def ingest(hour, data):
        at=t.replace(hour=hour)
        return store.classify_and_ingest(at,lambda:at,str(hour),data,4010,-89,detector)
    assert ingest(8,empty)=="accepted"
    store.set_empty_reference(slot_key(t),t)
    assert ingest(10,occupied)=="accepted"
    assert store.pending() is None
    store.configure_difference(10)
    assert ingest(12,occupied)=="accepted"
    assert store.pending()["event"]=="arrival"
    store.mark_sent(store.pending()["id"])
    assert ingest(14,occupied)=="accepted"
    assert store.pending() is None
    assert ingest(16,empty)=="accepted"
    assert store.snapshot()[0]["occupancy"]=="EMPTY"
    assert ingest(18,occupied)=="accepted"
    assert store.pending()["event"]=="arrival"
    store.configure_difference(None)
    assert store.pending() is None
    assert ingest(20,occupied)=="accepted"
    assert store.snapshot()[0]["occupancy"]=="UNKNOWN"
    assert store.pending() is None

def test_notification_settings_http(tmp_path):
    t=datetime(2026,12,16,14,tzinfo=JST)
    store=Store(tmp_path/"db",t)
    store.ingest(t,t,"empty",photo(),4010,-89,"UNKNOWN","test")
    store.set_empty_reference(slot_key(t),t)
    app=create_app(store,"d"*32,"p"*32,clock=lambda:t)
    path="/mailbox/reference/notification"
    origin={"Origin":"https://testserver"}
    with TestClient(app,base_url="https://testserver") as client:
        assert client.post(path,data={"mode":"on","threshold":"10"},headers=origin).status_code==401
        assert client.post("/mailbox/login",data={"user":"viewer","password":"p"*32},headers=origin,follow_redirects=False).status_code==303
        assert client.post(path,data={"mode":"on","threshold":"10"}).status_code==403
        revision=store.dashboard(t,1)[0]["observation"]["revision"]
        for bad in ("0","101","nan","inf"):
            assert client.post(path,data={"mode":"on","threshold":bad,"revision":revision},headers=origin).status_code==422
        assert client.post(path,data={"mode":"on","threshold":"10","revision":revision},headers=origin,follow_redirects=False).status_code==303
        assert store.dashboard(t,1)[0]["observation"]["threshold"]==10
        assert client.post(path,data={"mode":"off","revision":revision},headers=origin).status_code==409
        revision=store.dashboard(t,1)[0]["observation"]["revision"]
        assert client.post(path,data={"mode":"off","revision":revision},headers=origin,follow_redirects=False).status_code==303
        assert store.dashboard(t,1)[0]["observation"]["threshold"] is None

def test_operation_controls_and_roi(tmp_path):
    t=datetime(2026,12,16,14,tzinfo=JST)
    store=Store(tmp_path/"db",t)
    store.ingest(t,t,"empty",photo(),4010,-89,"UNKNOWN","test")
    store.set_empty_reference(slot_key(t),t)
    store.configure_difference(10)
    app=create_app(store,"d"*32,"p"*32,clock=lambda:t)
    origin={"Origin":"https://testserver"}
    with TestClient(app,base_url="https://testserver") as client:
        assert client.post("/mailbox/monitor/stop",headers=origin).status_code==401
        assert client.post("/mailbox/login",data={"user":"viewer","password":"p"*32},headers=origin,follow_redirects=False).status_code==303
        assert client.post("/mailbox/monitor/stop").status_code==403
        assert client.post("/mailbox/monitor/stop",headers=origin,follow_redirects=False).status_code==303
        assert Store(tmp_path/"db",t).snapshot()[0]["activated"]==""
        assert client.post("/mailbox/monitor/start",headers=origin,follow_redirects=False).status_code==303
        assert store.snapshot()[0]["activated"]==slot_key(t.replace(hour=16))
        assert client.post("/mailbox/notifications/test",headers=origin).status_code==409
        path="/mailbox/reference/roi"
        revision=store.dashboard(t,1)[0]["observation"]["revision"]
        assert client.post(path,data={"left":99,"top":0,"right":100,"bottom":100,"revision":revision},headers=origin).status_code==422
        assert client.post(path,data={"left":0,"top":0,"right":90,"bottom":100,"revision":revision},headers=origin,follow_redirects=False).status_code==303
        state=store.dashboard(t,1)[0]
        assert state["observation"]["roi"]==(0,0,90,100)
        assert state["observation"]["threshold"] is None
        diff=client.get("/mailbox/images/"+quote(slot_key(t),safe="")+"?view=difference")
        assert diff.status_code==200 and diff.headers["content-type"]=="image/png"
        html=client.get("/mailbox/").text
        assert "7日間の統計" in html and "判定範囲" in html and "監視を停止" in html

def test_queue_test_and_stats(tmp_path):
    t=datetime(2026,12,16,14,tzinfo=JST)
    store=Store(tmp_path/"db",t)
    store.ingest(t,t,"empty",photo(),4010,-89,"UNKNOWN","test")
    store.queue_test(t)
    assert store.pending()["event"]=="test"
    import pytest
    with pytest.raises(ValueError):
        store.queue_test(t+timedelta(seconds=30))
    store.mark_sent(store.pending()["id"])
    stats=store.dashboard(t+timedelta(hours=2,minutes=6),1)[0]["statistics"]
    assert stats["received"]==1 and stats["expected"]==2
    assert stats["notices"][0]["sent"]==1
