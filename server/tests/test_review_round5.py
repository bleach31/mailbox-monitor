from datetime import datetime,timedelta
from mailbox_monitor.domain import JST
from mailbox_monitor.storage import Store
from mailbox_monitor.detector import Decision
from mailbox_monitor.domain import Occupancy

def dt(h,m=0):
    return datetime(2026,12,16,h,m,tzinfo=JST)

def ingest(store,h,state="UNKNOWN"):
    return store.ingest(dt(h),dt(h),str(h),b"x",None,None,state,"test")

def drain(store):
    events=[]
    while item:=store.pending():
        events.append((item["event"],item["slot"]))
        store.mark_sent(item["id"])
    return events

def test_staging_cannot_suppress_first_active_arrival(tmp_path):
    path=tmp_path/"db"
    store=Store(path)
    ingest(store,8,"OCCUPIED")
    assert drain(store)==[]
    store=Store(path,dt(10))
    observed=[]
    def detector(jpeg,previous):
        observed.append(previous)
        return Decision(Occupancy.OCCUPIED,"test")
    assert store.classify_and_ingest(dt(10),lambda:dt(10),"10",b"y",None,None,detector)=="accepted"
    assert observed==[None]
    assert drain(store)==[("arrival",dt(10).isoformat())]

def test_pre_activation_does_not_notify(tmp_path):
    store=Store(tmp_path/"db",dt(12))
    ingest(store,8,"EMPTY")
    ingest(store,10,"OCCUPIED")
    assert drain(store)==[]
    ingest(store,12,"OCCUPIED")
    assert drain(store)==[("arrival",dt(12).isoformat())]

def test_recovery_before_monitor_tick_records_outage(tmp_path):
    path=tmp_path/"db"
    store=Store(path,dt(8))
    ingest(store,8)
    store=Store(path)
    # Server was not running at the 10 and 12 o'clock deadlines.
    ingest(store,14)
    assert drain(store)==[("offline",dt(12).isoformat()),("recovered",dt(14).isoformat())]
    store.monitor(dt(14,5))
    assert drain(store)==[]
    assert store.snapshot()[0]["health"]=="NORMAL"

def test_single_miss_not_offline(tmp_path):
    store=Store(tmp_path/"db",dt(8))
    ingest(store,8)
    ingest(store,12)
    assert drain(store)==[]

def test_old_unsent_events_respect_retention(tmp_path):
    store=Store(tmp_path/"db",dt(8))
    store.monitor(dt(10,5))
    assert store.pending()
    store.retain(dt(10)+timedelta(days=366))
    assert store.pending() is None

def test_calibration_change_never_reuses_old_image(tmp_path):
    store=Store(tmp_path/"db",dt(8))
    seen=[]
    class Detector:
        def __init__(self,revision):
            self.revision=revision
        def __call__(self,jpeg,previous):
            seen.append(previous)
            return Decision(Occupancy.OCCUPIED,"test",previous is not None)
    a=Detector("reference-v1:a")
    b=Detector("reference-v1:b")
    for h,detector in [(8,a),(10,b),(12,a),(14,a)]:
        assert store.classify_and_ingest(dt(h),lambda:dt(h),str(h),str(h).encode(),None,None,detector)=="accepted"
    assert seen==[None,None,None,b"12"]
    assert [event for event,_ in drain(store)]==["arrival","arrival","arrival","addition"]

def test_first_calibrated_unknown_alert_once(tmp_path):
    store=Store(tmp_path/"db",dt(8))
    class Detector:
        revision="reference-v1:a"
        def __call__(self,jpeg,previous):
            return Decision(Occupancy.UNKNOWN,"too_dark")
    for h in (8,10):
        store.classify_and_ingest(dt(h),lambda:dt(h),str(h),b"x",None,None,Detector())
    assert [event for event,_ in drain(store)]==["unknown"]
