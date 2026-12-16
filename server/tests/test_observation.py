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
        assert client.post(path,headers=origin,follow_redirects=False).status_code==303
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
        assert client.post(path,headers=origin).status_code==422
        assert client.post("/mailbox/reference/clear",headers=origin,follow_redirects=False).status_code==303
        assert client.get("/mailbox/images/reference").status_code==404

def test_difference():
    p=red_profile(photo())
    assert difference_percent(p,p)==0
    assert difference_percent(p,red_profile(photo(True)))>0
    assert difference_percent(p,None) is None
