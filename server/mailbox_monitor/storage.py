"""SQLite adapter: one transaction per capture or monitor evaluation."""
import sqlite3
from secrets import token_hex
from threading import RLock
from contextlib import contextmanager
from datetime import datetime, timedelta
from .domain import JST, accepts, health_at, slot_key, transition, next_slot, slots, GRACE
from .battery import low_battery_state, warning_forecast
from .observation import red_profile, difference_metrics, classify_difference, difference_image, parse_roi, classify_score, DEFAULT_COMPONENT_THRESHOLD
from .detector import UncalibratedDetector, Decision

SCHEMA_VERSION = 8

class StaleReference(ValueError):
    pass

def new_reference_revision():
    return "red-difference-v2:"+token_hex(16)

class Store:
    def __init__(self, path, activated=None, battery_curve=None):
        self.path = path
        self.notification_gate = RLock()
        self.battery_curve = battery_curve
        if activated is not None and activated.tzinfo is None:
            raise ValueError("activation timezone required")
        with self.tx() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("database schema is newer than this application")
            if version == 0 and db.execute("SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name NOT LIKE \'sqlite_%\' LIMIT 1").fetchone():
                raise RuntimeError("unsupported pre-release database")
            # executescript implicitly commits an active transaction; execute
            # each static DDL statement under the original BEGIN IMMEDIATE.
            schema = """
            CREATE TABLE IF NOT EXISTS capture(slot TEXT PRIMARY KEY, received TEXT NOT NULL,
              digest TEXT NOT NULL, jpeg BLOB, battery INTEGER, rssi INTEGER,
              occupancy TEXT NOT NULL, reason TEXT NOT NULL, detector_revision TEXT NOT NULL DEFAULT \'legacy\');
            CREATE TABLE IF NOT EXISTS manual_capture(id INTEGER PRIMARY KEY CHECK(id=1),
              received TEXT NOT NULL, digest TEXT NOT NULL, jpeg BLOB NOT NULL, battery INTEGER, rssi INTEGER);
            CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1),
              activated TEXT NOT NULL, occupancy TEXT NOT NULL, last_known TEXT NOT NULL,
              health TEXT NOT NULL, battery_health TEXT NOT NULL DEFAULT \'UNKNOWN\');
            CREATE TABLE IF NOT EXISTS empty_reference(id INTEGER PRIMARY KEY CHECK(id=1),
              slot TEXT NOT NULL, registered TEXT NOT NULL, jpeg BLOB NOT NULL,
              threshold REAL, revision TEXT);
            CREATE TABLE IF NOT EXISTS viewer_session(digest TEXT PRIMARY KEY, expires TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, event TEXT NOT NULL,
              slot TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
              next_attempt TEXT, cancelled INTEGER NOT NULL DEFAULT 0, UNIQUE(event,slot));
            CREATE TABLE IF NOT EXISTS auth_generation(id INTEGER PRIMARY KEY CHECK(id=1),
              fingerprint TEXT NOT NULL);
            """
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            # The previous deployed schema differs only by the cancellation flag.
            if version == 1:
                db.execute("ALTER TABLE outbox ADD COLUMN cancelled INTEGER NOT NULL DEFAULT 0")
                db.execute("""UPDATE outbox AS old SET cancelled=1
                    WHERE old.sent=0 AND old.event='offline'
                    AND EXISTS (SELECT 1 FROM outbox AS later
                        WHERE later.event='recovered' AND later.id>old.id AND later.slot>=old.slot)""")
            reference_columns = {r["name"] for r in db.execute("PRAGMA table_info(empty_reference)")}
            if "threshold" not in reference_columns:
                db.execute("ALTER TABLE empty_reference ADD COLUMN threshold REAL")
            if "revision" not in reference_columns:
                db.execute("ALTER TABLE empty_reference ADD COLUMN revision TEXT")
            db.execute("UPDATE empty_reference SET revision=? WHERE revision IS NULL",(new_reference_revision(),))
            if "roi" not in reference_columns:
                db.execute("ALTER TABLE empty_reference ADD COLUMN roi TEXT NOT NULL DEFAULT '0,0,100,100'")
            columns = {r["name"] for r in db.execute("PRAGMA table_info(state)")}
            if "monitor_override" not in columns:
                db.execute("ALTER TABLE state ADD COLUMN monitor_override INTEGER NOT NULL DEFAULT 0")
            if "battery_health" not in columns:
                db.execute("ALTER TABLE state ADD COLUMN battery_health TEXT NOT NULL DEFAULT 'UNKNOWN'")
            db.execute("INSERT OR IGNORE INTO state(id,activated,occupancy,last_known,health) VALUES(1,?,?,?,?)",
                       (slot_key(activated) if activated is not None else "", "UNKNOWN", "UNKNOWN", "UNKNOWN"))
            # First explicit enrollment enables an existing staging database.
            if activated is not None:
                db.execute("UPDATE state SET activated=?,health='UNKNOWN' WHERE id=1 AND activated='' AND monitor_override=0",
                           (slot_key(activated),))
            # The old raw-pixel threshold is not comparable to the new
            # connected-component threshold. Preserve reference/ROI/enablement,
            # reset only the active experimental detector's comparison epoch,
            # and never recalculate historical records or sent notifications.
            if version < 8:
                old_reference = db.execute("SELECT threshold FROM empty_reference WHERE id=1").fetchone()
                if old_reference:
                    enabled = old_reference["threshold"] is not None
                    db.execute("UPDATE empty_reference SET threshold=?,revision=? WHERE id=1",
                               (DEFAULT_COMPONENT_THRESHOLD if enabled else None,new_reference_revision()))
                    if enabled:
                        self._reset_occupancy(db)
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete=ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def classify_and_ingest(self, slot, clock, digest, jpeg, battery, rssi, detector):
        # Evaluate the deadline after acquiring the same lock used by the monitor.
        # An expired request cannot overwrite state after a missed-slot decision.
        with self.tx() as db:
            now = clock()
            if not accepts(slot, now):
                raise ValueError("slot outside acceptance window")
            key = slot_key(slot)
            existing = db.execute("SELECT digest FROM capture WHERE slot=?", (key,)).fetchone()
            if existing:
                return "duplicate" if existing["digest"] == digest else "conflict"
            latest = db.execute("SELECT max(slot) FROM capture").fetchone()[0]
            if latest is not None and latest > key:
                return "stale"
            state = db.execute("SELECT activated FROM state WHERE id=1").fetchone()
            revision = getattr(detector,"revision","injected")
            reference = db.execute("SELECT jpeg,threshold,revision,roi FROM empty_reference WHERE id=1").fetchone() if isinstance(detector, UncalibratedDetector) else None
            if reference and reference["threshold"] is not None:
                revision = reference["revision"]
            cutoff = state["activated"] if state["activated"] and key >= state["activated"] else ""
            # Every change starts a new comparison epoch, including a change back.
            other = db.execute("SELECT max(slot) FROM capture WHERE slot>=? AND detector_revision!=?",
                               (cutoff,revision)).fetchone()[0] or ""
            prior = db.execute("SELECT occupancy,jpeg FROM capture WHERE occupancy!='UNKNOWN' AND detector_revision=? AND slot>=? AND slot>? AND slot>=? ORDER BY slot DESC LIMIT 1",
                               (revision,cutoff,other,slot_key(now-timedelta(days=30)))).fetchone()
            previous = prior["jpeg"] if prior and prior["occupancy"]=="OCCUPIED" else None
            if reference and reference["threshold"] is not None:
                prior_state = db.execute("SELECT last_known FROM state WHERE id=1").fetchone()[0]
                latest_revision = db.execute("SELECT detector_revision FROM capture ORDER BY slot DESC LIMIT 1").fetchone()
                known = prior_state if latest_revision and latest_revision[0] == revision else "UNKNOWN"
                result = classify_difference(reference["jpeg"], jpeg, previous, reference["threshold"], known, parse_roi(reference["roi"]))
            else:
                result = detector(jpeg, previous)
            return self._ingest(db,slot,now,digest,jpeg,battery,rssi,result.occupancy,result.reason,result.added,revision)

    def ingest(self, slot, now, digest, jpeg, battery, rssi, occupancy, reason, added=False):
        with self.tx() as db:
            return self._ingest(db,slot,now,digest,jpeg,battery,rssi,occupancy,reason,added)

    def _ingest(self, db, slot, now, digest, jpeg, battery, rssi, occupancy, reason, added, revision="injected"):
        key = slot_key(slot)
        row = db.execute("SELECT digest FROM capture WHERE slot=?", (key,)).fetchone()
        if row:
            return "duplicate" if row["digest"] == digest else "conflict"
        state = db.execute("SELECT * FROM state WHERE id=1").fetchone()
        latest = db.execute("SELECT max(slot) FROM capture").fetchone()[0]
        if latest is not None and latest > key:
            return "stale"
        active = bool(state["activated"] and key >= state["activated"])
        prior_active = db.execute("SELECT max(slot) FROM capture WHERE slot>=?", (state["activated"],)).fetchone()[0] if active else None
        previous, last_known = state["occupancy"], state["last_known"]
        latest_revision = db.execute("SELECT detector_revision FROM capture ORDER BY slot DESC LIMIT 1").fetchone()
        if (active and prior_active is None) or (latest_revision and latest_revision["detector_revision"] != revision):
            previous = last_known = "UNKNOWN"
        known, event = transition(previous, last_known, occupancy, added)
        # A first operational or newly calibrated frame may itself be unusable.
        # Uncalibrated commissioning is intentionally quiet.
        if active and occupancy=="UNKNOWN" and revision.startswith(("reference-v1:","red-difference-v2:")) and (
                prior_active is None or (latest_revision and latest_revision["detector_revision"]!=revision)):
            event="unknown"
        # A server restart or delayed monitor tick must not hide a completed outage.
        # Evaluate previous slots before the new capture is visible.
        missed_health, due = health_at(now, datetime.fromisoformat(state["activated"]),
                            datetime.fromisoformat(prior_active) if prior_active else None) if active else ("UNKNOWN",None)
        was_offline = active and (state["health"]=="OFFLINE" or missed_health=="OFFLINE")
        if active and missed_health=="OFFLINE" and state["health"]!="OFFLINE":
            self.enqueue(db,"offline",slot_key(due))
        db.execute("INSERT INTO capture(slot,received,digest,jpeg,battery,rssi,occupancy,reason,detector_revision) VALUES(?,?,?,?,?,?,?,?,?)",
                   (key, slot_key(now), digest, jpeg, battery, rssi, occupancy, reason, revision))
        db.execute("UPDATE state SET occupancy=?,last_known=? WHERE id=1", (occupancy, known))
        if revision=="uncalibrated-v1":
            event=None
        if active and event:
            self.enqueue(db, event, key)
        self.check_battery(db,battery,key)
        if active:
            if was_offline:
                # Keep historical rows and uniqueness; do not claim they were sent.
                db.execute("UPDATE outbox SET cancelled=1 WHERE event=\'offline\' AND sent=0 AND slot<=?", (key,))
                self.enqueue(db, "recovered", key)
            db.execute("UPDATE state SET health='NORMAL' WHERE id=1")
        return "accepted"

    def check_battery(self, db, battery, key):
        previous = db.execute("SELECT battery_health FROM state WHERE id=1").fetchone()[0]
        percent = self.battery_curve.estimate(battery) if self.battery_curve else None
        health, alert = low_battery_state(previous,percent,battery)
        if health != previous:
            db.execute("UPDATE state SET battery_health=? WHERE id=1",(health,))
        if health=="NORMAL" and previous=="LOW":
            db.execute("UPDATE outbox SET cancelled=1 WHERE sent=0 AND event='low_battery'")
        if alert:
            self.enqueue(db,"low_battery",key)

    @staticmethod
    def enqueue(db, event, key):
        db.execute("INSERT OR IGNORE INTO outbox(event,slot) VALUES(?,?)", (event, key))

    def monitor(self, now):
        with self.tx() as db:
            state = db.execute("SELECT * FROM state WHERE id=1").fetchone()
            if not state["activated"]:
                return
            recent = db.execute("SELECT max(slot) FROM capture WHERE slot>=?", (state["activated"],)).fetchone()[0]
            health, due = health_at(now, datetime.fromisoformat(state["activated"]),
                                    datetime.fromisoformat(recent) if recent else None)
            if health == "OFFLINE" and state["health"] != "OFFLINE":
                self.enqueue(db, "offline", slot_key(due))
            db.execute("UPDATE state SET health=? WHERE id=1", (health,))

    def configure_monitor(self, enabled, now):
        with self.notification_gate, self.tx() as db:
            now = now() if callable(now) else now
            state = db.execute("SELECT activated FROM state WHERE id=1").fetchone()
            if enabled and state["activated"]:
                return
            start = slot_key(next_slot(now)) if enabled else ""
            db.execute("UPDATE state SET activated=?,monitor_override=1,health='UNKNOWN' WHERE id=1", (start,))
            self._reset_occupancy(db)
            db.execute("UPDATE outbox SET cancelled=1 WHERE sent=0 AND event IN ('offline','recovered')")

    def queue_test(self, now):
        with self.notification_gate, self.tx() as db:
            now = now() if callable(now) else now
            latest = db.execute("SELECT max(slot) FROM outbox WHERE event='test'").fetchone()[0]
            if latest and latest > slot_key(now-timedelta(seconds=60)):
                raise ValueError("test notification already requested")
            db.execute("UPDATE outbox SET cancelled=1 WHERE event='test' AND sent=0")
            self.enqueue(db,"test",slot_key(now))

    @staticmethod
    def _verify_reference_revision(db, expected):
        row=db.execute("SELECT revision FROM empty_reference WHERE id=1").fetchone()
        actual=row["revision"] if row else "none"
        if expected is not None and expected!=actual:
            raise StaleReference("reference settings changed")

    def configure_roi(self, roi, expected=None):
        roi = parse_roi(roi)
        value = ",".join(map(str,roi))
        with self.notification_gate, self.tx() as db:
            self._verify_reference_revision(db,expected)
            row = db.execute("SELECT jpeg,roi FROM empty_reference WHERE id=1").fetchone()
            if not row or red_profile(row["jpeg"],roi) is None:
                raise ValueError("reference or ROI unusable")
            if row["roi"] == value:
                return
            db.execute("UPDATE empty_reference SET roi=?,threshold=NULL,revision=? WHERE id=1",(value,new_reference_revision()))
            self._reset_occupancy(db)

    def difference_view(self,key,now):
        with self.tx() as db:
            ref = db.execute("SELECT jpeg,roi FROM empty_reference WHERE id=1").fetchone()
            current = db.execute("SELECT jpeg FROM capture WHERE slot=? AND slot>=? AND jpeg IS NOT NULL",
                                 (key,slot_key(now-timedelta(days=30)))).fetchone()
        if not ref or not current:
            return None
        return difference_image(ref["jpeg"],current["jpeg"],parse_roi(ref["roi"]))

    def snapshot(self):
        with self.tx() as db:
            state = dict(db.execute("SELECT * FROM state WHERE id=1").fetchone())
            rows = [dict(r) for r in db.execute(
                "SELECT slot,received,battery,rssi,occupancy,reason,jpeg IS NOT NULL AS has_image FROM capture ORDER BY slot DESC LIMIT 32")]
            return state, rows

    def dashboard(self, now, page):
        """Consistent snapshot; image history pagination independent of latest capture."""
        fields = "slot,received,battery,rssi,occupancy,reason,detector_revision,jpeg IS NOT NULL AS has_image"
        start = now.astimezone(JST).replace(hour=0,minute=0,second=0,microsecond=0)
        end = start+timedelta(days=1)
        with self.tx() as db:
            state = dict(db.execute("SELECT * FROM state WHERE id=1").fetchone())
            latest = db.execute(f"SELECT {fields} FROM capture ORDER BY slot DESC LIMIT 1").fetchone()
            today = [dict(r) for r in db.execute(f"SELECT {fields} FROM capture WHERE slot>=? AND slot<? ORDER BY slot",
                     (slot_key(start),slot_key(end)))]
            rows = [dict(r) for r in db.execute(f"SELECT {fields} FROM capture WHERE slot>=? ORDER BY slot DESC LIMIT 33 OFFSET ?",
                    (slot_key(now-timedelta(days=30)),(page-1)*32))]
            cutoff = slot_key(now-timedelta(days=30))
            latest = dict(latest) if latest else None
            if latest and latest["slot"] < cutoff:
                latest["has_image"] = 0
            reference = db.execute("SELECT slot,registered,jpeg,threshold,revision,roi FROM empty_reference WHERE id=1").fetchone()
            # Copy the snapshot under lock; decode images outside the transaction.
            photos = {}
            if reference:
                keys = {r["slot"] for r in rows[:32] if r["has_image"]}
                if latest and latest["has_image"]:
                    keys.add(latest["slot"])
                for key in keys:
                    photo = db.execute("SELECT jpeg FROM capture WHERE slot=?", (key,)).fetchone()
                    photos[key] = photo["jpeg"]
            since = now-timedelta(days=7)
            series = [dict(r) for r in db.execute("SELECT slot,battery,rssi FROM capture WHERE slot>=? AND slot<=? ORDER BY slot",(slot_key(since),slot_key(now)))]
            occupancy_series = [dict(r) for r in db.execute(
                "SELECT slot,occupancy,detector_revision FROM capture WHERE slot>=? AND slot<=? ORDER BY slot",
                (slot_key(start-timedelta(days=6)),slot_key(now)))]
            occupancy_30d = [dict(r) for r in db.execute(
                "SELECT slot,occupancy,detector_revision FROM capture WHERE slot>=? AND slot<=? ORDER BY slot",
                (slot_key(now-timedelta(days=30)),slot_key(now)))]
            notices = [dict(r) for r in db.execute("SELECT event,slot,sent,attempts,cancelled,next_attempt FROM outbox ORDER BY id DESC LIMIT 20")]
        if reference:
            roi = parse_roi(reference["roi"])
            base = red_profile(reference["jpeg"],roi)
            metrics = {key:difference_metrics(base,red_profile(photo,roi)) for key,photo in photos.items()}
            scores = {key:value.largest if value else None for key,value in metrics.items()}
            state["observation"] = {"slot":reference["slot"],"registered":reference["registered"],"scores":scores,"metrics":metrics,"threshold":reference["threshold"],"roi":roi,"revision":reference["revision"]}
            # Re-evaluate the displayed image under current settings, without
            # modifying historical decisions, last_known or the outbox.
            if reference["threshold"] is not None and latest and latest["has_image"]:
                preview = classify_score(scores.get(latest["slot"]), reference["threshold"])
                state["observation"]["latest_preview"] = {
                    "occupancy":preview.occupancy, "reason":preview.reason}

        due = []
        if state["activated"]:
            activated = datetime.fromisoformat(state["activated"])
            for offset in range(8):
                due.extend(slot_key(s) for s in slots(start.date()-timedelta(days=offset))
                           if s>=max(since,activated) and s+GRACE<=now)
        received = {r["slot"] for r in series}
        state["statistics"] = {"series":series,"expected":len(due),"received":sum(k in received for k in due),"notices":notices,"warning_days":warning_forecast(series,now),"occupancy_series":occupancy_series,"occupancy_30d":occupancy_30d}
        return state, latest, today, rows[:32], len(rows)>32

    def set_empty_reference(self, key, now, expected=None):
        with self.notification_gate, self.tx() as db:
            now = now() if callable(now) else now
            self._verify_reference_revision(db,expected)
            row = db.execute("SELECT jpeg FROM capture WHERE slot=? AND slot>=? AND jpeg IS NOT NULL",
                             (key, slot_key(now-timedelta(days=30)))).fetchone()
            if row is None:
                raise ValueError("capture unavailable")
            if red_profile(row["jpeg"]) is None:
                raise ValueError("reference too dark or low contrast")
            db.execute("INSERT OR REPLACE INTO empty_reference(id,slot,registered,jpeg,revision) VALUES(1,?,?,?,?)",
                       (key, slot_key(now), row["jpeg"],new_reference_revision()))
            self._reset_occupancy(db)

    def configure_difference(self, threshold, expected=None):
        if threshold is not None and not 0.1 <= threshold <= 100:
            raise ValueError("threshold must be between 0.1 and 100")
        with self.notification_gate, self.tx() as db:
            self._verify_reference_revision(db,expected)
            row = db.execute("SELECT threshold FROM empty_reference WHERE id=1").fetchone()
            if row is None:
                raise ValueError("reference required")
            if row["threshold"] == threshold:
                return
            db.execute("UPDATE empty_reference SET threshold=?,revision=? WHERE id=1",
                       (threshold, new_reference_revision()))
            self._reset_occupancy(db)

    def clear_empty_reference(self, expected=None):
        with self.notification_gate, self.tx() as db:
            self._verify_reference_revision(db,expected)
            db.execute("DELETE FROM empty_reference")
            self._reset_occupancy(db)

    @staticmethod
    def _reset_occupancy(db):
        db.execute("UPDATE state SET occupancy='UNKNOWN',last_known='UNKNOWN' WHERE id=1")
        db.execute("UPDATE outbox SET cancelled=1 WHERE sent=0 AND event IN ('arrival','addition','unknown')")

    def ingest_manual(self, now, digest, jpeg, battery, rssi):
        # A single latest test photo, never included in scheduled capture/state.
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO manual_capture VALUES(1,?,?,?,?,?)",
                       (slot_key(now),digest,jpeg,battery,rssi))
            self.check_battery(db,battery,slot_key(now))
        return "accepted"

    def latest_manual(self, now):
        with self.tx() as db:
            row = db.execute("SELECT received,battery,rssi FROM manual_capture WHERE received>=?",
                             (slot_key(now-timedelta(days=30)),)).fetchone()
            return dict(row) if row else None

    def image(self, key, now):
        with self.tx() as db:
            if key == "reference":
                row = db.execute("SELECT jpeg FROM empty_reference WHERE id=1").fetchone()
                return row[0] if row else None
            if key == "manual":
                row = db.execute("SELECT jpeg FROM manual_capture WHERE received>=?",
                                 (slot_key(now-timedelta(days=30)),)).fetchone()
                return row[0] if row else None
            row = db.execute("SELECT jpeg FROM capture WHERE slot=? AND slot>=?",
                             (key, slot_key(now-timedelta(days=30)))).fetchone()
            return row[0] if row else None

    def pending(self, now=None):
        with self.tx() as db:
            if now is None:
                row = db.execute("SELECT * FROM outbox WHERE sent=0 AND cancelled=0 ORDER BY id LIMIT 1").fetchone()
            else:
                db.execute("UPDATE outbox SET cancelled=1 WHERE event='test' AND sent=0 AND slot<=?",
                           (slot_key(now-timedelta(minutes=10)),))
                row = db.execute(
                    "SELECT * FROM outbox WHERE sent=0 AND cancelled=0 AND (next_attempt IS NULL OR next_attempt<=?) ORDER BY id LIMIT 1",
                    (slot_key(now),)).fetchone()
            return dict(row) if row else None

    def defer(self, item_id, now):
        with self.tx() as db:
            row = db.execute("SELECT attempts FROM outbox WHERE id=? AND sent=0 AND cancelled=0", (item_id,)).fetchone()
            if row is None:
                return
            attempts = row["attempts"] + 1
            seconds = min(3600, 60 * (2 ** min(attempts-1, 6)))
            db.execute("UPDATE outbox SET attempts=?,next_attempt=? WHERE id=? AND sent=0 AND cancelled=0",
                       (attempts,slot_key(now+timedelta(seconds=seconds)),item_id))

    def mark_sent(self, item_id):
        with self.tx() as db:
            db.execute("UPDATE outbox SET sent=1 WHERE id=?", (item_id,))

    def configure_viewer(self, fingerprint):
        with self.tx() as db:
            row = db.execute("SELECT fingerprint FROM auth_generation WHERE id=1").fetchone()
            if row is None or row["fingerprint"] != fingerprint:
                db.execute("DELETE FROM viewer_session")
                db.execute("INSERT OR REPLACE INTO auth_generation VALUES(1,?)",(fingerprint,))

    def create_session(self, digest, now, expires, fingerprint=None):
        with self.tx() as db:
            db.execute("DELETE FROM viewer_session WHERE expires<=?", (slot_key(now),))
            if fingerprint is not None and not db.execute(
                    "SELECT 1 FROM auth_generation WHERE id=1 AND fingerprint=?",(fingerprint,)).fetchone():
                raise ValueError("stale viewer configuration")
            # Keep a bounded number of sessions; refuse rather than silently revoke others.
            if db.execute("SELECT count(*) FROM viewer_session").fetchone()[0] >= 64:
                raise ValueError("too many active sessions")
            db.execute("INSERT INTO viewer_session VALUES(?,?)", (digest, slot_key(expires)))

    def session_valid(self, digest, now, fingerprint=None):
        with self.tx() as db:
            if fingerprint is not None and not db.execute(
                    "SELECT 1 FROM auth_generation WHERE id=1 AND fingerprint=?",(fingerprint,)).fetchone():
                return False
            return db.execute("SELECT 1 FROM viewer_session WHERE digest=? AND expires>?",
                              (digest, slot_key(now))).fetchone() is not None

    def revoke_session(self, digest):
        with self.tx() as db:
            db.execute("DELETE FROM viewer_session WHERE digest=?", (digest,))

    def retain(self, now):
        with self.tx() as db:
            db.execute("DELETE FROM manual_capture WHERE received<?", (slot_key(now-timedelta(days=30)),))
            db.execute("UPDATE capture SET jpeg=NULL WHERE slot<? AND jpeg IS NOT NULL", (slot_key(now-timedelta(days=30)),))
            db.execute("DELETE FROM capture WHERE slot<?", (slot_key(now-timedelta(days=365)),))
            db.execute("DELETE FROM outbox WHERE slot<?", (slot_key(now-timedelta(days=365)),))
            db.execute("DELETE FROM viewer_session WHERE expires<=?", (slot_key(now),))
