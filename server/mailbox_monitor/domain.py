"""Pure schedule and state rules."""
from datetime import datetime, timedelta, timezone
from enum import StrEnum

JST = timezone(timedelta(hours=9))
HOURS = (8, 10, 12, 14, 16, 18, 20, 21)
GRACE = timedelta(minutes=5)

def slots(day):
    return tuple(datetime(day.year, day.month, day.day, h, tzinfo=JST) for h in HOURS)

def slot_key(value):
    return value.astimezone(JST).isoformat(timespec="seconds")

def parse_slot(raw):
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        raise ValueError("timezone required")
    value = value.astimezone(JST)
    if value not in slots(value.date()) or raw != slot_key(value):
        raise ValueError("invalid slot")
    return value

def next_slot(now):
    local = now.astimezone(JST)
    return next(s for day in (local.date(), local.date()+timedelta(days=1))
                for s in slots(day) if s > local)

def due_slots(now, activated, limit=2):
    local = now.astimezone(JST)
    candidates = [s for offset in (0, 1) for s in slots(local.date()-timedelta(days=offset))
                  if s >= activated and s + GRACE <= now]
    return sorted(candidates)[-limit:]

def health_at(now, activated, latest):
    """Consecutive expired slots, never count unscheduled night hours."""
    if activated is None:
        return "UNKNOWN", None
    due = due_slots(now, activated)
    if not due:
        return ("NORMAL" if latest is not None else "UNKNOWN"), None
    missing = sum(1 for s in due if latest is None or s > latest)
    return ("OFFLINE" if missing >= 2 else "DEGRADED" if missing else "NORMAL"), due[-1]

def accepts(slot, now):
    # Half-open interval: no race between deadline and monitor.
    return slot <= now < slot + GRACE

class Occupancy(StrEnum):
    EMPTY = "EMPTY"
    OCCUPIED = "OCCUPIED"
    UNKNOWN = "UNKNOWN"

def transition(previous, last_known, current, added=False):
    if current == Occupancy.UNKNOWN:
        return last_known, "unknown" if previous != current else None
    event = ("arrival" if last_known != Occupancy.OCCUPIED else "addition" if added else None) if current == Occupancy.OCCUPIED else None
    return current, event
