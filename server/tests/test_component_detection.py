"""Regression for coherent mail changes vs scattered high-area noise."""
from datetime import datetime
from io import BytesIO
from PIL import Image
from mailbox_monitor.domain import JST, slot_key
from mailbox_monitor.detector import UncalibratedDetector
from mailbox_monitor.observation import (
    DEFAULT_COMPONENT_THRESHOLD, PROFILE_SIZE, difference_metrics, red_profile,
    classify_difference, difference_image,
)
from mailbox_monitor.storage import Store
from mailbox_monitor.dashboard import render_dashboard


def frame(kind="empty"):
    im = Image.new("RGB", PROFILE_SIZE, (50,50,50))
    im.paste((30,30,30),(0,0,160,20))
    im.paste((75,75,75),(0,100,160,120))
    if kind == "noise":
        # Many disjoint 4x4 changes (over 16% total), none larger than 0.1%.
        for y in range(24,98,8):
            for x in range(0,160,8):
                im.paste((180,180,180),(x,y,x+4,y+4))
    if kind in ("mail","two"):
        # One thin horizontal envelope edge, about 6.25% of the scene.
        im.paste((180,180,180),(20,70,140,80))
    if kind == "two":
        im.paste((180,180,180),(20,35,140,45))
    if kind == "dark":
        im.paste((0,0,0),(0,0,160,120))
    out = BytesIO()
    im.save(out,format="JPEG",quality=100)
    return out.getvalue()


def at(hour):
    return datetime(2026,12,18,hour,tzinfo=JST)


def test_coherent_component_beats_total_area():
    base = red_profile(frame())
    noise = difference_metrics(base,red_profile(frame("noise")))
    mail = difference_metrics(base,red_profile(frame("mail")))
    assert noise.raw > 15 > mail.raw
    assert noise.cleaned > mail.cleaned  # removal alone is insufficient
    assert noise.largest < DEFAULT_COMPONENT_THRESHOLD < mail.largest
    assert difference_metrics(base,base).largest == 0
    assert difference_metrics(base,None) is None
    assert classify_difference(frame(),frame("noise"),None,4,"UNKNOWN").occupancy == "EMPTY"
    assert classify_difference(frame(),frame("mail"),None,4,"UNKNOWN").occupancy == "OCCUPIED"
    assert classify_difference(frame(),frame("dark"),None,4,"UNKNOWN").occupancy == "UNKNOWN"


def test_overlay_and_addition():
    base,mail,two = frame(),frame("mail"),frame("two")
    threshold = DEFAULT_COMPONENT_THRESHOLD
    previous = lambda current,old: classify_difference(base,current,old,threshold,"OCCUPIED")
    assert previous(two,mail).added
    assert not previous(mail,two).added
    assert not previous(mail,mail).added
    assert not previous(frame("noise"),mail).added
    with Image.open(BytesIO(difference_image(base,mail))) as im:
        # Profile is 160x120; display is transposed and enlarged to 320x240.
        # The same coherent region that decides occupancy is highlighted red.
        assert im.size == (240,320)
        red = sum(pixel == (250,85,65) for pixel in im.get_flattened_data())
        assert abs(red / (240*320)*100 - difference_metrics(red_profile(base),red_profile(mail)).largest) < .01


def test_v7_migration_preview_and_live_agree(tmp_path):
    path = tmp_path/"db"
    store = Store(path,at(8))
    detector = UncalibratedDetector()
    assert store.classify_and_ingest(at(8),lambda:at(8),"empty",frame(),4000,-80,detector) == "accepted"
    store.set_empty_reference(slot_key(at(8)),at(8))
    store.configure_difference(20)
    assert store.ingest(at(10),at(10),"old-mail",frame("mail"),4000,-80,"EMPTY","red_difference_empty") == "accepted"
    with store.tx() as db:
        db.execute("PRAGMA user_version=7")
        db.execute("UPDATE empty_reference SET revision='red-difference-v1:old'")
        db.execute("UPDATE capture SET detector_revision='red-difference-v1:old' WHERE slot=?", (slot_key(at(10)),))
        store.enqueue(db,"arrival",slot_key(at(10)))  # unsent old algorithm alert
    store = Store(path)
    state,latest,today,rows,more = store.dashboard(at(10),1)
    obs = state["observation"]
    assert obs["threshold"] == 4
    assert obs["revision"].startswith("red-difference-v2:")
    assert obs["slot"] == slot_key(at(8))
    assert obs["roi"] == (0,0,100,100)
    assert latest["occupancy"] == "EMPTY"  # historical decision unchanged
    assert obs["latest_preview"]["occupancy"] == "OCCUPIED"
    assert state["occupancy"] == "UNKNOWN"
    assert store.pending() is None
    html = render_dashboard(state,latest,today,rows,more,at(10),1,observation_enabled=True)
    assert "最大連結領域" in html and "ノイズ除去後" in html
    assert "現在の設定で再判定した結果" in html
    assert store.classify_and_ingest(at(12),lambda:at(12),"mail",frame("mail"),4000,-80,detector) == "accepted"
    assert store.snapshot()[0]["occupancy"] == "OCCUPIED"
    assert store.pending()["event"] == "arrival"
    store.mark_sent(store.pending()["id"])
    assert store.classify_and_ingest(at(14),lambda:at(14),"mail2",frame("mail"),4000,-80,detector) == "accepted"
    assert store.pending() is None
    store.configure_difference(5)
    assert Store(path).dashboard(at(14),1)[0]["observation"]["threshold"] == 5


def test_disabled_migration_stays_disabled(tmp_path):
    path = tmp_path/"db"
    store = Store(path,at(8))
    store.ingest(at(8),at(8),"empty",frame(),4000,-80,"UNKNOWN","test")
    store.set_empty_reference(slot_key(at(8)),at(8))
    with store.tx() as db:
        db.execute("PRAGMA user_version=7")
        db.execute("UPDATE empty_reference SET revision='red-difference-v1:old'")
    after = Store(path).dashboard(at(8),1)[0]["observation"]
    assert after["threshold"] is None
    assert after["revision"].startswith("red-difference-v2:")
    assert "latest_preview" not in after
