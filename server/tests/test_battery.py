from datetime import datetime
from mailbox_monitor.domain import JST
from mailbox_monitor.battery import load_curve
from mailbox_monitor.storage import Store
import pytest

def test_battery_curve_and_notification(tmp_path):
    curve=load_curve('[[3300,0],[3700,50],[4200,100]]')
    assert curve.estimate(3500)==25
    assert curve.estimate(None) is None
    assert curve.estimate(5000) is None
    with pytest.raises(ValueError):
        load_curve('[[3300,0],[3300,100]]')
    def dt(h):return datetime(2026,12,16,h,tzinfo=JST)
    store=Store(tmp_path/"db",dt(8),curve)
    for h,mv,alert in [(8,3400,True),(10,3400,False),(12,None,False),(14,3500,False),(16,3700,False),(18,3400,True)]:
        store.ingest(dt(h),dt(h),str(h),b"x",mv,None,"UNKNOWN","test")
        event=store.pending()
        if alert:
            assert event["event"]=="low_battery"
            store.mark_sent(event["id"])
        else:assert event is None
    assert store.snapshot()[0]["battery_health"]=="LOW"
