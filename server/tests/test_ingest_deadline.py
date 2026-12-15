from datetime import datetime, timedelta
from mailbox_monitor.domain import JST
from mailbox_monitor.storage import Store
from mailbox_monitor.application import CaptureService
from mailbox_monitor.detector import UncalibratedDetector
import pytest

def test_deadline_rechecked_after_decode(tmp_path):
    slot=datetime(2026,12,16,8,tzinfo=JST)
    now=[slot+timedelta(minutes=4,seconds=59)]
    store=Store(tmp_path/"db",slot)
    def slow_validate(data):
        now[0]=slot+timedelta(minutes=5)
        return data
    service=CaptureService(store,slow_validate,UncalibratedDetector(),lambda:now[0])
    with pytest.raises(ValueError,match="outside acceptance"):
        service.receive(slot.isoformat(),b"x",None,None)
    store.monitor(now[0])
    assert store.snapshot()[0]["health"]=="DEGRADED"
    assert store.snapshot()[1]==[]
