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

def test_voltage_warning_without_curve_in_test_and_scheduled_mode(tmp_path):
    from datetime import timedelta
    start=datetime(2026,12,16,8,tzinfo=JST)
    store=Store(tmp_path/"voltage")
    for minute,mv,expected in [(0,3900,False),(1,3601,False),(2,3600,True),
                               (3,3500,False),(4,None,False),(5,3699,False),
                               (6,3700,False),(7,3599,True)]:
        store.ingest_manual(start+timedelta(minutes=minute),str(minute),b"x",mv,-80)
        event=store.pending()
        if expected:
            assert event and event["event"]=="low_battery"
            store.mark_sent(event["id"])
        else:
            assert event is None
    assert store.snapshot()[1]==[]
    store.ingest(start,start,"s",b"x",3800,-80,"UNKNOWN","test")
    later=start+timedelta(hours=2)
    store.ingest(later,later,"s2",b"x",3600,-80,"UNKNOWN","test")
    assert store.pending()["event"]=="low_battery"

def test_warning_forecast():
    from datetime import datetime,timedelta
    from mailbox_monitor.battery import warning_forecast
    from mailbox_monitor.domain import JST,slot_key
    start=datetime(2026,12,16,8,tzinfo=JST)
    series=[{"slot":slot_key(start+timedelta(days=d,hours=h)),"battery":4100-20*d}
            for d in range(7) for h in (0,2,4)]
    now=start+timedelta(days=6,hours=5)
    assert warning_forecast(series,now)==19
    assert warning_forecast(series[-5:],now) is None
    series[-1]["battery"]=4200
    assert warning_forecast(series,now) is None
    assert warning_forecast(series,now+timedelta(days=2)) is None
