from datetime import datetime
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from mailbox_monitor.imaging import brighten_jpeg, validate_jpeg
from mailbox_monitor.domain import JST
from mailbox_monitor.main import create_app
from mailbox_monitor.storage import Store

def jpeg(value):
    buf = BytesIO()
    Image.new("RGB", (32, 32), (value,)*3).save(buf, "JPEG")
    return buf.getvalue()

def test_brighten_preserves_black_and_normal():
    for value in (0, 128, 255):
        data = jpeg(value)
        assert brighten_jpeg(data) == data
    data = jpeg(5)
    with Image.open(BytesIO(brighten_jpeg(data))) as im:
        assert im.size == (32, 32)
        assert im.getpixel((0,0))[0] > 50

def test_bright_view_only(tmp_path):
    now = datetime(2026,12,16,9,30,tzinfo=JST)
    store = Store(tmp_path/"db")
    original = validate_jpeg(jpeg(5))
    store.ingest_manual(now,"test",original,3900,-50)
    app = create_app(store,"d"*32,"p"*32,clock=lambda: now)
    path = "/mailbox/images/manual"
    with TestClient(app,base_url="https://testserver") as client:
        assert client.get(path+"?view=bright").status_code == 401
        assert client.post("/mailbox/login",data={"user":"viewer","password":"p"*32},headers={"Origin":"https://testserver"},follow_redirects=False).status_code == 303
        assert client.get(path).content == original
        assert client.get(path+"?view=bright").content == brighten_jpeg(original)
        assert "補正前の画像" in client.get("/mailbox/").text
        assert store.image("manual",now) == original
