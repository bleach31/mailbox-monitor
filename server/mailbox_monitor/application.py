"""Capture orchestration; adapters injected at construction."""
import hashlib
from .domain import GRACE, parse_slot
class CaptureService:
    def __init__(self, store, validator, detector, clock):
        self.store, self.validator, self.detector, self.clock = store, validator, detector, clock

    def receive(self, raw_slot, data, battery, rssi):
        now = self.clock()
        slot = parse_slot(raw_slot)
        if not slot <= now <= slot + GRACE:
            raise ValueError("slot outside acceptance window")
        jpeg = self.validator(data)
        state, reason = self.detector(jpeg)
        return self.store.ingest(slot, now, hashlib.sha256(data).hexdigest(), jpeg, battery, rssi, state, reason)
