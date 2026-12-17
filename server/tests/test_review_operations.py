from datetime import datetime,timedelta
from threading import Thread,Event
from io import BytesIO
from PIL import Image
from mailbox_monitor.domain import JST,slot_key
from mailbox_monitor.storage import Store
from mailbox_monitor.delivery import deliver_one
from mailbox_monitor.detector import UncalibratedDetector
from mailbox_monitor.observation import difference_image
from mailbox_monitor.dashboard import render_dashboard

def at(h=8):
    return datetime(2026,12,16,h,tzinfo=JST)

def photo(dark=False):
    im=Image.new("RGB",(64,48),(0,0,0) if dark else (40,5,2))
    if not dark:
        im.paste((100,5,2),(0,0,32,24))
    b=BytesIO()
    im.save(b,"JPEG")
    return b.getvalue()

def test_first_unusable_frame_reports_once(tmp_path):
    s=Store(tmp_path/"db",at())
    d=UncalibratedDetector()
    def put(h,jpeg):
        return s.classify_and_ingest(at(h),lambda:at(h),str(h),jpeg,4000,-89,d)
    assert put(8,photo())=="accepted"
    s.set_empty_reference(slot_key(at()),at())
    s.configure_difference(10)
    assert put(10,photo(True))=="accepted"
    assert s.pending()["event"]=="unknown"
    s.mark_sent(s.pending()["id"])
    assert put(12,photo(True))=="accepted"
    assert s.pending() is None

def test_recharge_cancels_unsent_warning(tmp_path):
    s=Store(tmp_path/"db")
    s.ingest_manual(at(),"low",b"x",3500,-89)
    assert s.pending()["event"]=="low_battery"
    s.ingest_manual(at(10),"charged",b"x",4000,-89)
    assert s.pending() is None
    assert s.snapshot()[0]["battery_health"]=="NORMAL"
    assert s.dashboard(at(10),1)[0]["statistics"]["notices"][0]["cancelled"]==1

def test_operator_stop_serializes_with_delivery(tmp_path):
    s=Store(tmp_path/"db",at())
    s.ingest(at(),at(),"1",b"x",4000,-89,"OCCUPIED","test")
    started,release,stopped=Event(),Event(),Event()
    def notify(item):
        started.set()
        assert release.wait(5)
    sender=Thread(target=lambda:deliver_one(s,notify,at))
    def stop():
        s.configure_monitor(False,at())
        stopped.set()
    sender.start()
    assert started.wait(2)
    operator=Thread(target=stop)
    operator.start()
    try:
        assert not stopped.wait(.05)
    finally:
        release.set()
        sender.join(5)
        operator.join(5)
    assert stopped.is_set()
    assert s.pending() is None
    assert s.snapshot()[0]["activated"]==""

def test_roi_difference_aspect_ratio():
    with Image.open(BytesIO(difference_image(photo(),photo(),(0,0,50,100)))) as im:
        assert im.height==320 and im.width==120

def test_paused_label_and_reset_reason(tmp_path):
    s=Store(tmp_path/"db",at())
    s.ingest(at(),at(),"1",photo(),4000,-89,"OCCUPIED","test")
    s.set_empty_reference(slot_key(at()),at())
    s.configure_monitor(False,at())
    html=render_dashboard(*s.dashboard(at(),1),at(),1,observation_enabled=True)
    assert "監視: 停止中" in html
    assert "設定変更後の定時撮影を待っています" in html

def test_stale_reference_and_test_expiry(tmp_path):
    import pytest
    from mailbox_monitor.storage import StaleReference
    s=Store(tmp_path/"db",at())
    s.ingest(at(),at(),"1",photo(),4000,-89,"UNKNOWN","test")
    s.set_empty_reference(slot_key(at()),at(),"none")
    rev=s.dashboard(at(),1)[0]["observation"]["revision"]
    s.configure_difference(10,rev)
    with pytest.raises(StaleReference):
        s.configure_roi((0,0,90,100),rev)
    with pytest.raises(StaleReference):
        s.clear_empty_reference(rev)
    s.queue_test(at())
    s.queue_test(at()+timedelta(minutes=1))
    assert s.pending()["slot"]==slot_key(at()+timedelta(minutes=1))
    assert s.pending(at()+timedelta(minutes=11)) is None

def test_roi_uses_display_coordinates():
    from mailbox_monitor.observation import red_profile,difference_percent
    im=Image.new("RGB",(100,80),(40,5,2))
    # Gradient remains in both halves; a patch in sensor bottom-right
    # belongs only to display top-left after TRANSVERSE.
    for x in range(100):
        im.paste((40+x//2,5,2),(x,0,x+1,80))
    before=BytesIO()
    im.save(before,"JPEG",quality=100)
    im.paste((200,5,2),(75,60,100,80))
    after=BytesIO()
    im.save(after,"JPEG",quality=100)
    a,b=before.getvalue(),after.getvalue()
    assert difference_percent(red_profile(a,(0,0,50,50)),red_profile(b,(0,0,50,50)))>10
    assert difference_percent(red_profile(a,(50,50,100,100)),red_profile(b,(50,50,100,100)))==0

def test_roi_revision_survives_restart(tmp_path):
    s=Store(tmp_path/"db",at())
    s.ingest(at(),at(),"1",photo(),4000,-89,"UNKNOWN","test")
    s.set_empty_reference(slot_key(at()),at())
    rev=s.dashboard(at(),1)[0]["observation"]["revision"]
    s.configure_roi((0,0,90,100),rev)
    config=s.dashboard(at(),1)[0]["observation"]
    restored=Store(tmp_path/"db").dashboard(at(),1)[0]["observation"]
    assert restored==config
    assert restored["revision"]!=rev

def test_latest_preview_after_enable_preserves_history_and_notifications(tmp_path):
    from mailbox_monitor.observation import classify_score
    s=Store(tmp_path/"db",at())
    d=UncalibratedDetector()
    s.classify_and_ingest(at(),lambda:at(),"empty",photo(),4000,-89,d)
    s.set_empty_reference(slot_key(at()),at())
    s.configure_difference(10)
    before=s.snapshot()
    state,latest,today,rows,more=s.dashboard(at(),1)
    assert state["observation"]["latest_preview"]["occupancy"]=="EMPTY"
    html=render_dashboard(state,latest,today,rows,more,at(),1,observation_enabled=True)
    assert '<span class="value">郵便物なし</span>' in html
    assert "現在の設定で再判定した結果" in html
    assert "撮影時: 判定不能" in html
    assert s.snapshot()==before
    assert s.pending() is None
    # Once a new image is ingested, its operational result is authoritative.
    s.classify_and_ingest(at(10),lambda:at(10),"empty2",photo(),4000,-89,d)
    assert s.snapshot()[0]["occupancy"]=="EMPTY"
    assert "現在の設定で再判定した結果" not in render_dashboard(*s.dashboard(at(10),1),at(10),1,observation_enabled=True)
    assert s.pending() is None
    assert classify_score(.52,10).occupancy=="EMPTY"
    assert classify_score(5,10).occupancy=="EMPTY"
    assert classify_score(5.01,10).occupancy=="EMPTY"
    assert classify_score(10.01,20).occupancy=="EMPTY"
    assert classify_score(19.99,20).occupancy=="EMPTY"
    assert classify_score(20,20).occupancy=="OCCUPIED"
    assert classify_score(10,10).occupancy=="OCCUPIED"
    assert classify_score(None,10).occupancy=="UNKNOWN"

def test_preview_never_suppresses_first_operational_arrival(tmp_path):
    s=Store(tmp_path/"db",at())
    d=UncalibratedDetector()
    s.classify_and_ingest(at(),lambda:at(),"empty",photo(),4000,-89,d)
    s.set_empty_reference(slot_key(at()),at())
    im=Image.open(BytesIO(photo())).convert("RGB")
    im.paste((210,5,2),(32,24,64,48))
    buf=BytesIO()
    im.save(buf,"JPEG")
    occupied=buf.getvalue()
    s.classify_and_ingest(at(10),lambda:at(10),"mail",occupied,4000,-89,d)
    s.configure_difference(10)
    assert s.dashboard(at(10),1)[0]["observation"]["latest_preview"]["occupancy"]=="OCCUPIED"
    assert s.pending() is None
    assert s.snapshot()[0]["occupancy"]=="UNKNOWN"
    s.classify_and_ingest(at(12),lambda:at(12),"mail2",occupied,4000,-89,d)
    assert s.pending()["event"]=="arrival"
