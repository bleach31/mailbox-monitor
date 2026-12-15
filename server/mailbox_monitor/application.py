"""Capture orchestration; adapters injected at construction."""
import hashlib
from .domain import accepts, parse_slot
class CaptureService:
    def __init__(self, store, validator, detector, clock):
        self.store, self.validator, self.detector, self.clock = store, validator, detector, clock

    def receive_manual(self, data, battery, rssi):
        jpeg = self.validator(data)
        return self.store.ingest_manual(self.clock(), hashlib.sha256(data).hexdigest(), jpeg, battery, rssi)

    def receive(self, raw_slot, data, battery, rssi):
        now = self.clock()
        slot = parse_slot(raw_slot)
        if not accepts(slot, now):
            raise ValueError("slot outside acceptance window")
        jpeg = self.validator(data)
        digest = hashlib.sha256(data).hexdigest()
        return self.store.classify_and_ingest(slot, self.clock, digest, jpeg, battery, rssi, self.detector)
