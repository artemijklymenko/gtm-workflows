"""The print vendor stand-in. Written apart from the pipeline and kept in its own SQLite file, so that it survives a pipeline restart.

Modes: `honours_keys` (a repeated idempotency key gets the first answer back) and `ignores_keys` (a repeat creates a second job).
Faults come from a plan file: unreachable windows, unreadable photos, a rejected file, a lost response, part shipments,
shipping more than ordered, a repeated tracking number, a repeated update and a job for an order that does not exist."""
import hashlib
import json
import math
import random
import sqlite3
from datetime import timedelta

from .config import dt, iso
from .printspec import payload_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(job_id TEXT PRIMARY KEY, key TEXT, order_id TEXT, qty INTEGER, payload_hash TEXT, accepted_at TEXT, status TEXT, ghost INTEGER DEFAULT 0, submit_seq INTEGER);
CREATE TABLE IF NOT EXISTS updates(seq INTEGER PRIMARY KEY AUTOINCREMENT, update_id TEXT, job_id TEXT, key TEXT, kind TEXT, qty_shipped INTEGER, tracking_no TEXT, visible_at TEXT);
CREATE TABLE IF NOT EXISTS file_attempts(day TEXT PRIMARY KEY, n INTEGER);
CREATE TABLE IF NOT EXISTS flags(k TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS submits(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, day TEXT, n_lines INTEGER, outcome TEXT);
"""


class VendorUnavailable(Exception):
    pass


class VendorTimeout(Exception):
    """The vendor may or may not have acted."""


class Vendor:
    def __init__(self, path, plan, cfg, mode=None, seed=0):
        self.cfg = cfg
        self.plan = plan
        self.mode = mode or cfg["vendor"]["mode"]
        assert self.mode in ("honours_keys", "ignores_keys")
        self.seed = seed
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA synchronous=OFF")
        self.db.executescript(SCHEMA)
        self.db.commit()
        self.windows = [(dt(a), dt(b)) for a, b in plan.get("unreachable", [])]
        self.bad_photos = set(plan.get("unreadable_photo_refs", []))

    def close(self):
        self.db.close()

    # ---------------------------------------------------------- helpers
    def _down(self, now):
        return any(a <= now < b for a, b in self.windows)

    def _guard(self, now):
        if self._down(now):
            raise VendorUnavailable("vendor unreachable")

    def _rng(self, *parts):
        return random.Random(":".join(str(p) for p in (self.seed,) + parts))

    def _tracking(self, order_id, suffix=""):
        return "TRK-" + hashlib.sha1(f"{self.seed}:{order_id}{suffix}".encode()).hexdigest()[:8].upper()

    def _flag(self, k):
        if self.db.execute("SELECT 1 FROM flags WHERE k=?", (k,)).fetchone():
            return True
        self.db.execute("INSERT INTO flags(k) VALUES(?)", (k,))
        return False

    def _add_update(self, job_id, key, kind, qty, tracking, at, dup=False):
        uid = f"VU-{job_id}-{kind}-{qty}"
        self.db.execute("INSERT INTO updates(update_id,job_id,key,kind,qty_shipped,tracking_no,visible_at) VALUES(?,?,?,?,?,?,?)", (uid, job_id, key, kind, qty, tracking, iso(at)))
        if dup:
            self.db.execute("INSERT INTO updates(update_id,job_id,key,kind,qty_shipped,tracking_no,visible_at) VALUES(?,?,?,?,?,?,?)", (uid, job_id, key, kind, qty, tracking, iso(at + timedelta(minutes=25))))

    def _create_job(self, key, line_payload, now, seq):
        n = self.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] + 1
        job_id = f"VJ-{n:05d}"
        order_id = key.split(":")[0]
        qty = line_payload["qty"]
        self.db.execute("INSERT INTO jobs(job_id,key,order_id,qty,payload_hash,accepted_at,status,submit_seq) VALUES(?,?,?,?,?,?,?,?)", (job_id, key, order_id, qty, payload_hash(line_payload), iso(now), "accepted", seq))
        v = self.cfg["vendor"]
        rng = self._rng("job", job_id, key)
        prod = now + timedelta(minutes=rng.randint(v["production_delay_hours"][0] * 60, v["production_delay_hours"][1] * 60))
        ship = prod + timedelta(minutes=rng.randint(v["ship_delay_hours"][0] * 60, v["ship_delay_hours"][1] * 60))
        self._add_update(job_id, key, "in_production", 0, "", prod)
        dup = order_id in self.plan.get("dup_update_orders", [])
        part = self.plan.get("partial", {}).get(order_id)
        trk = self._tracking(order_id)
        dt_pair = self.plan.get("dup_tracking") or []
        if len(dt_pair) == 2 and order_id == dt_pair[1]:
            trk = self._tracking(dt_pair[0])
        if part and qty >= 2:
            first = max(1, min(qty - 1, math.ceil(qty * part["first_share"])))
            self._add_update(job_id, key, "shipped", first, trk, ship, dup)
            if part["complete"]:
                rest = ship + timedelta(minutes=rng.randint(v["partial_rest_delay_hours"][0] * 60, v["partial_rest_delay_hours"][1] * 60))
                self._add_update(job_id, key, "shipped", qty, self._tracking(order_id, "b"), rest)
        elif order_id in self.plan.get("overship", []):
            self._add_update(job_id, key, "shipped", qty + 1, trk, ship, dup)
        else:
            self._add_update(job_id, key, "shipped", qty, trk, ship, dup)
        return job_id

    def _ghosts(self, now):
        for g in self.plan.get("ghost_jobs", []):
            at = dt(g["ship_at"])
            if now >= at and not self._flag("ghost:" + g["key"]):
                n = self.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] + 1
                job_id = f"VJ-{n:05d}"
                self.db.execute("INSERT INTO jobs(job_id,key,order_id,qty,payload_hash,accepted_at,status,ghost) VALUES(?,?,?,?,?,?,?,1)", (job_id, g["key"], g["key"].split(":")[0], g["qty"], "", iso(at - timedelta(days=1)), "accepted"))
                self._add_update(job_id, g["key"], "shipped", g["qty"], self._tracking(g["key"]), at)
                self.db.commit()

    # ---------------------------------------------------------- API
    def submit(self, day, lines, now):
        """`lines` are print payloads. Returns a dict. Raises VendorUnavailable or VendorTimeout."""
        self._guard(now)
        n_att = self.db.execute("SELECT n FROM file_attempts WHERE day=?", (day,)).fetchone()
        self.db.execute("INSERT INTO file_attempts(day,n) VALUES(?,1) ON CONFLICT(day) DO UPDATE SET n=n+1", (day,))
        seq = self.db.execute("INSERT INTO submits(at,day,n_lines,outcome) VALUES(?,?,?,?)", (iso(now), day, len(lines), "")).lastrowid
        if day in self.plan.get("file_truncated_days", []) and not n_att:
            self.db.execute("UPDATE submits SET outcome='rejected FILE_TRUNCATED' WHERE id=?", (seq,))
            self.db.commit()
            return {"status": "rejected", "reason": "FILE_TRUNCATED", "retryable": True, "keys": []}
        bad = sorted(l["key"] for l in lines if any(b["photo_ref"] in self.bad_photos for b in l["badges"]))
        if bad:
            self.db.execute("UPDATE submits SET outcome='rejected PHOTO_UNREADABLE' WHERE id=?", (seq,))
            self.db.commit()
            return {"status": "rejected", "reason": "PHOTO_UNREADABLE", "retryable": False, "keys": bad}
        results = []
        for l in sorted(lines, key=lambda x: x["key"]):
            key, h = l["key"], payload_hash(l)
            row = self.db.execute("SELECT * FROM jobs WHERE key=? AND ghost=0 ORDER BY job_id LIMIT 1", (key,)).fetchone()
            if row and self.mode == "honours_keys":
                if row["payload_hash"] != h:
                    results.append({"key": key, "status": "rejected", "reason": "KEY_REUSED_DIFFERENT_PAYLOAD"})
                else:
                    results.append({"key": key, "status": "accepted", "job_id": row["job_id"], "replay": True})
                continue
            results.append({"key": key, "status": "accepted", "job_id": self._create_job(key, l, now, seq), "replay": False})
        self.db.execute("UPDATE submits SET outcome='accepted' WHERE id=?", (seq,))
        self.db.commit()
        if day in self.plan.get("lost_response_days", []) and not self._flag("lost:" + day):
            self.db.commit()
            raise VendorTimeout("response lost")
        return {"status": "accepted", "lines": results}

    def lookup(self, keys, now):
        self._guard(now)
        out = {}
        for k in keys:
            rows = self.db.execute("SELECT * FROM jobs WHERE key=? AND ghost=0 ORDER BY job_id", (k,)).fetchall()
            if rows:
                out[k] = {"job_id": rows[0]["job_id"], "n_jobs": len(rows), "payload_hash": rows[0]["payload_hash"]}
        return out

    def cancel(self, key, now):
        self._guard(now)
        rows = self.db.execute("SELECT * FROM jobs WHERE key=? AND status!='cancelled' ORDER BY job_id", (key,)).fetchall()
        if not rows:
            return {"result": "unknown"}
        done = True
        why = ""
        for r in rows:
            prod = self.db.execute("SELECT visible_at FROM updates WHERE job_id=? AND kind='in_production' LIMIT 1", (r["job_id"],)).fetchone()
            if prod and dt(prod["visible_at"]) > now:
                self.db.execute("UPDATE jobs SET status='cancelled' WHERE job_id=?", (r["job_id"],))
                self.db.execute("DELETE FROM updates WHERE job_id=?", (r["job_id"],))
            else:
                done = False
                why = "already in production or shipped"
        self.db.commit()
        return {"result": "cancelled"} if done else {"result": "refused", "why": why}

    def updates(self, cursor, now, limit=500):
        """Visible updates after the cursor `visible_at|seq`. Returns (list, new cursor)."""
        self._guard(now)
        self._ghosts(now)
        c_at, c_seq = (cursor.split("|") + ["0"])[:2] if cursor else ("", "0")
        rows = self.db.execute("SELECT * FROM updates WHERE visible_at<=? AND (visible_at>? OR (visible_at=? AND seq>?)) ORDER BY visible_at, seq LIMIT ?", (iso(now), c_at, c_at, int(c_seq), limit)).fetchall()
        out = [dict(r) for r in rows]
        new = f"{rows[-1]['visible_at']}|{rows[-1]['seq']}" if rows else cursor
        return out, new

    def list_jobs(self, now):
        self._guard(now)
        self._ghosts(now)
        out = []
        for r in self.db.execute("SELECT * FROM jobs ORDER BY job_id"):
            shipped = self.db.execute("SELECT COALESCE(MAX(qty_shipped),0) FROM updates WHERE job_id=? AND kind='shipped' AND visible_at<=?", (r["job_id"], iso(now))).fetchone()[0]
            out.append({"job_id": r["job_id"], "key": r["key"], "order_id": r["order_id"], "qty": r["qty"], "shipped_qty": shipped, "status": r["status"], "ghost": r["ghost"]})
        return out

    # ---------------------------------------------------------- facts for tests and reports (not part of the API)
    def jobs_per_key(self):
        out = {}
        for r in self.db.execute("SELECT key, COUNT(*) n FROM jobs WHERE ghost=0 GROUP BY key"):
            out[r["key"]] = r["n"]
        return out

    def submit_calls(self):
        return self.db.execute("SELECT COUNT(*) FROM submits").fetchone()[0]
