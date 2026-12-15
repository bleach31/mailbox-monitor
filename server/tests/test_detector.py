from io import BytesIO
from PIL import Image, ImageDraw
import pytest
from mailbox_monitor.detector import Calibration, ReferenceDetector, UncalibratedDetector
from mailbox_monitor.domain import Occupancy, JST
from mailbox_monitor.storage import Store
from mailbox_monitor.application import CaptureService
from mailbox_monitor.imaging import validate_jpeg
from datetime import datetime

def image(boxes=(), dark=False, size=(160,120)):
    im=Image.new("RGB",size,(0,0,0) if dark else (75,75,75))
    d=ImageDraw.Draw(im)
    if not dark:
        d.rectangle((0,0,size[0]-1,25),fill=(110,110,110))
        for box in boxes:
            d.rectangle(box,fill=(220,220,220))
    out=BytesIO()
    im.save(out,"JPEG",quality=95)
    return out.getvalue()

def config():
    return Calibration(.015,.04,.03,15,15,45)

def test_reference_detector():
    empty=image()
    detector=ReferenceDetector(empty,config())
    one=image([(20,40,65,80)])
    two=image([(20,40,65,80),(90,45,145,85)])
    assert detector(empty).occupancy==Occupancy.EMPTY
    assert detector(one).occupancy==Occupancy.OCCUPIED
    assert detector(two,one).added
    assert not detector(one,two).added
    assert not detector(one,one).added
    assert detector(image(dark=True),one).occupancy==Occupancy.UNKNOWN
    assert detector(image(size=(320,240))).occupancy==Occupancy.UNKNOWN
    assert UncalibratedDetector()(one).occupancy==Occupancy.UNKNOWN
    with pytest.raises(ValueError):
        ReferenceDetector(image(dark=True),config())

def test_detection_ingest_state_and_notifications(tmp_path):
    def dt(h):
        return datetime(2026,12,16,h,tzinfo=JST)
    now=[dt(8)]
    store=Store(tmp_path/"db",now[0])
    svc=CaptureService(store,validate_jpeg,ReferenceDetector(image(),config()),lambda:now[0])
    one=image([(20,40,65,80)])
    two=image([(20,40,65,80),(90,45,145,85)])
    for h,picture,expected in [(8,image(),None),(10,one,"arrival"),(12,image(dark=True),"unknown"),(14,two,"addition"),(16,image(),None)]:
        now[0]=dt(h)
        assert svc.receive(now[0].isoformat(),picture,None,None)=="accepted"
        assert svc.receive(now[0].isoformat(),picture,None,None)=="duplicate"
        pending=store.pending()
        if expected:
            assert pending["event"]==expected
            store.mark_sent(pending["id"])
        else:
            assert pending is None
    assert store.snapshot()[0]["occupancy"]=="EMPTY"
