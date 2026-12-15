"""SQLite adapter: one transaction per capture or monitor evaluation."""
import sqlite3
from contextlib import contextmanager
from .domain import due_slots, slot_key, transition, Occupancy

class Store:
    def __init__(self, path, now):
        self.path = path
        with self.tx() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS capture(slot TEXT PRIMARY KEY, received TEXT NOT NULL,
              digest TEXT NOT NULL, jpeg BLOB, battery INTEGER, rssi INTEGER,
              occupancy TEXT NOT NULL, reason TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1),
              activated TEXT NOT NULL, occupancy TEXT NOT NULL, last_known TEXT NOT NULL,
              health TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, event TEXT NOT NULL,
              slot TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0, UNIQUE(event,slot));
            """)
            db.execute("INSERT OR IGNORE INTO state VALUES(1,?,?,?,?)",
                       (slot_key(now), "UNKNOWN", "UNKNOWN", "UNKNOWN"))

    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def ingest(self, slot, now, digest, jpeg, battery, rssi, occupancy, reason):
        key = slot_key(slot)
        with self.tx() as db:
            row = db.execute("SELECT digest FROM capture WHERE slot=?", (key,)).fetchone()
            if row:
                return "duplicate" if row["digest"] == digest else "conflict"
            state = db.execute("SELECT * FROM state WHERE id=1").fetchone()
            known, event = transition(state["occupancy"], state["last_known"], occupancy)
            db.execute("INSERT INTO capture VALUES(?,?,?,?,?,?,?,?)",
                       (key, slot_key(now), digest, jpeg, battery, rssi, occupancy, reason))
            db.execute("UPDATE state SET occupancy=?,last_known=? WHERE id=1", (occupancy, known))
            if event:
                self.enqueue(db, event, key)
            if state["health"] == "OFFLINE":
                self.enqueue(db, "recovered", key)
            db.execute("UPDATE state SET health='NORMAL' WHERE id=1")
            return "accepted"

    @staticmethod
    def enqueue(db, event, key):
        db.execute("INSERT OR IGNORE INTO outbox(event,slot) VALUES(?,?)", (event, key))

    def monitor(self, now):
        from datetime import datetime
        with self.tx() as db:
            state = db.execute("SELECT * FROM state WHERE id=1").fetchone()
            # A newer received slot (still in grace) supersedes earlier misses.
            recent = db.execute("SELECT max(slot) FROM capture").fetchone()[0]
            due = due_slots(now, datetime.fromisoformat(state["activated"]))
            missing = 0
            for slot in reversed(due):
                if recent and recent >= slot_key(slot):
                    break
                missing += 1
            if not due:
                return
            health = "OFFLINE" if missing >= 2 else "DEGRADED" if missing else "NORMAL"
            if health == "OFFLINE" and state["health"] != "OFFLINE":
                self.enqueue(db, "offline", slot_key(due[-1]))
            db.execute("UPDATE state SET health=? WHERE id=1", (health,))

    def snapshot(self):
        with self.tx() as db:
            state = dict(db.execute("SELECT * FROM state WHERE id=1").fetchone())
            rows = [dict(r) for r in db.execute(
                "SELECT slot,received,battery,rssi,occupancy,reason,jpeg IS NOT NULL AS has_image FROM capture ORDER BY slot DESC LIMIT 32")]
            return state, rows

    def image(self, key):
        with self.tx() as db:
            row = db.execute("SELECT jpeg FROM capture WHERE slot=?", (key,)).fetchone()
            return row[0] if row else None

    def pending(self):
        with self.tx() as db:
            row = db.execute("SELECT * FROM outbox WHERE sent=0 ORDER BY id LIMIT 1").fetchone()
            return dict(row) if row else None

    def mark_sent(self, item_id):
        with self.tx() as db:
            db.execute("UPDATE outbox SET sent=1 WHERE id=?", (item_id,))

    def retain(self, now):
        from datetime import timedelta
        with self.tx() as db:
            db.execute("UPDATE capture SET jpeg=NULL WHERE slot<? AND jpeg IS NOT NULL", (slot_key(now-timedelta(days=30)),))
            db.execute("DELETE FROM capture WHERE slot<?", (slot_key(now-timedelta(days=365)),))
            db.execute("DELETE FROM outbox WHERE sent=1 AND slot<?", (slot_key(now-timedelta(days=365)),))
