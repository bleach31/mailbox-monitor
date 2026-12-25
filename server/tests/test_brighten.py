from datetime import datetime
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from mailbox_monitor.imaging import brighten_jpeg, validate_jpeg, WHITE_LED_LUT, WHITE_LED_GAMMA
from mailbox_monitor.domain import JST
from mailbox_monitor.main import create_app
from mailbox_monitor.storage import Store

def jpeg(value):
    buf = BytesIO()
    Image.new("RGB", (32, 32), (value,)*3).save(buf, "JPEG")
    return buf.getvalue()

def test_white_led_tone_curve():
    assert WHITE_LED_GAMMA == .75
    assert WHITE_LED_LUT[0] == 0 and WHITE_LED_LUT[255] == 255
    assert all(a <= b for a,b in zip(WHITE_LED_LUT,WHITE_LED_LUT[1:]))
    assert max(WHITE_LED_LUT[:255]) < 255
    assert WHITE_LED_LUT[64] > 64 and WHITE_LED_LUT[128] > 128
    for value in (0,5,49,101,128,255):
        with Image.open(BytesIO(brighten_jpeg(jpeg(value)))) as im:
            assert im.mode == "RGB"
            assert all(abs(v-WHITE_LED_LUT[value]) <= 2 for v in im.getpixel((0,0)))

def test_white_led_preserves_color_and_orientation():
    # Distinct non-square quadrants; GREEN/BLUE deliberately unrelated.
    im = Image.new("RGB",(64,32))
    im.paste((25,220,20),(0,0,32,16))
    im.paste((50,20,220),(32,0,64,16))
    im.paste((75,220,220),(0,16,32,32))
    im.paste((100,20,20),(32,16,64,32))
    buf = BytesIO()
    im.save(buf,"JPEG",quality=100,subsampling=0)
    with Image.open(BytesIO(brighten_jpeg(buf.getvalue()))) as result:
        assert result.size == (32,64)
        assert result.mode == "RGB"
        # TRANSVERSE: bottom right -> top left; top left -> bottom right.
        for xy,rgb in [((8,16),(100,20,20)),((24,16),(50,20,220)),
                       ((8,48),(75,220,220)),((24,48),(25,220,20))]:
            assert all(abs(v-WHITE_LED_LUT[c]) <= 4
                       for v,c in zip(result.getpixel(xy),rgb))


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

def test_scheduled_bright_view_is_display_only(tmp_path):
    now=datetime(2026,12,16,14,0,tzinfo=JST)
    store=Store(tmp_path/"scheduled.db")
    original=validate_jpeg(jpeg(49))
    store.ingest(now,now,"scheduled",original,4010,-89,"UNKNOWN","test")
    before=store.snapshot()
    app=create_app(store,"d"*32,"p"*32,clock=lambda:now)
    from urllib.parse import quote
    from mailbox_monitor.domain import slot_key
    path="/mailbox/images/"+quote(slot_key(now),safe="")
    with TestClient(app,base_url="https://testserver") as client:
        assert client.get(path+"?view=bright").status_code==401
        assert client.post("/mailbox/login",data={"user":"viewer","password":"p"*32},headers={"Origin":"https://testserver"},follow_redirects=False).status_code==303
        assert client.get(path).content==original
        assert client.get(path+"?view=bright").content==brighten_jpeg(original)
        assert "カラー・向き補正" in client.get("/mailbox/").text
    assert store.image(slot_key(now),now)==original
    assert store.snapshot()==before

def test_non_jpeg_rejected_by_all_image_paths():
    from PIL import UnidentifiedImageError
    from mailbox_monitor.detector import Calibration, profile
    from mailbox_monitor.observation import red_profile

    config = Calibration(.01,.04,.02,5,5,15)
    for fmt,mode in (("PNG","RGB"),("TIFF","I")):
        buf = BytesIO()
        Image.new(mode,(32,32)).save(buf,fmt)
        data = buf.getvalue()
        for decoder in (validate_jpeg, brighten_jpeg, red_profile,
                        lambda jpeg: profile(jpeg,config)):
            try:
                decoder(data)
            except (ValueError, UnidentifiedImageError):
                pass
            else:
                raise AssertionError(f"{fmt} unexpectedly accepted by {decoder}")
