"""Sender that is safe to retry. Idempotency keys, bounded retries with backoff on a simulated clock, a dead-letter queue.

The rule for a lost response: after any ambiguous outcome (a timeout), the next step is a lookup by key in finance, never a blind
resend. A redrive from the dead-letter queue starts the same way. Nothing here sleeps; the caller passes `now`.
"""
import json
import sqlite3
from bisect import bisect_right
from datetime import datetime, timedelta

from .finance_stub import Rejected, Timeout, Unavailable

KILL_POINTS = ("before_call", "after_call", "after_write")
PERSON = ("dead_rejected", "dead_changed")       # queue labels for items that wait for a person and are never redriven


class ProcessKilled(BaseException):
    """Raised by a test hook to model the process dying at a point of the send. Nothing after the raise runs, in memory or on disk."""


def _dt(x):
    return None if x is None else x.isoformat()


def _undt(x):
    return None if x is None else datetime.fromisoformat(x)


class SendItem:
    def __init__(self, payload, now):
        self.key = payload["idempotency_key"]
        self.payload = payload
        self.deal_id = payload["deal_id"]
        self.period_no = payload["period_no"]
        self.state = "pending"        # pending, sent, dead
        self.attempts = 0             # failed operations since the last (re)start
        self.next_at = now
        self.ambiguous = False        # the last send may have created the invoice
        self.last_error = ""
        self.dead_reason = ""
        self.redrives = 0
        self.enqueued_at = now
        self.sent_at = None
        self.finance_id = None
        self.created_at = None        # as stamped by finance
        self.how = ""                 # created, or found_by_key
        self.attempting = False       # a create call may be in flight: written to disk before the call, cleared when the outcome is known

    FIELDS = ("key", "payload", "deal_id", "period_no", "state", "attempts", "ambiguous", "last_error", "dead_reason", "redrives",
              "finance_id", "created_at", "how", "attempting")
    TIMES = ("next_at", "enqueued_at", "sent_at")

    def to_json(self):
        d = {f: getattr(self, f) for f in self.FIELDS}
        d.update({t: _dt(getattr(self, t)) for t in self.TIMES})
        return json.dumps(d, sort_keys=True)

    @classmethod
    def from_json(cls, text):
        d = json.loads(text)
        item = cls(d["payload"], _undt(d["enqueued_at"]))
        for f in cls.FIELDS:
            setattr(item, f, d[f])
        for t in cls.TIMES:
            setattr(item, t, _undt(d[t]))
        return item

    def dead_label(self):
        return "dead_rejected" if self.dead_reason.startswith("rejected") else "dead_changed" if self.dead_reason.startswith("changed") else "dead_retries_exhausted"

    def waiting(self):
        """Not yet in finance and not waiting for a person: pending, or dead and waiting for the daily redrive."""
        return self.state == "pending" or (self.state == "dead" and self.dead_reason == "retries_exhausted")


class Sender:
    """The send queue. With `store_path` every change is written to SQLite (one row per item, one commit per change), so a restart finds
    the queue as it was. An item that was being sent when the process died (`attempting`) is treated as ambiguous: the first step for it is a lookup by key.
    `hook(point, item)` is called at the points in KILL_POINTS, for tests that model a dead process. Without `store_path` nothing is written (unit tests)."""

    def __init__(self, finance, cfg, store_path=None, hook=None, guard=None):
        self.finance, self.cfg = finance, cfg["sender"]
        self.max_redrives = cfg["dlq"]["max_redrives"]
        self.items = {}
        self._open = {}               # items not yet sent and not waiting for a person: what step and the monitor look at
        self.hook = hook
        self.guard = guard            # guard(item, now): None to go ahead, or a reason to stop the send because the deal changed since it was ready
        self.slots = {}               # (deal, period) to the key that holds it
        self.db = None
        self.recovered = 0            # items found mid-send at start and turned into a lookup
        if store_path is not None:
            self._open_store(store_path)
        self.call_log = []            # (time, failed) for every finance call the sender made
        self.stats = {"dead_lettered": 0, "max_attempts_seen": 0}     # dead_lettered: items that ran out of attempts, once per time they did, redrives included
        self._call_times = []

    # ---- the persisted queue ----
    def _open_store(self, path):
        self.db = sqlite3.connect(str(path), isolation_level=None)      # autocommit: each save is one atomic transaction
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS items (seq INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE NOT NULL, body TEXT NOT NULL)")
        for (body,) in self.db.execute("SELECT body FROM items ORDER BY seq").fetchall():
            item = SendItem.from_json(body)
            if item.attempting:
                item.attempting, item.ambiguous = False, True        # the process died mid-send: the invoice may exist
                self.recovered += 1
                self._save(item)
            self.items[item.key] = item
            self.slots[(item.deal_id, item.period_no)] = item.key
            if item.waiting():
                self._open[item.key] = item

    def _save(self, item):
        if self.db is not None:
            self.db.execute("INSERT INTO items (key, body) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET body = excluded.body", (item.key, item.to_json()))

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def _kill(self, point, item):
        if self.hook is not None:
            self.hook(point, item)

    def slot_conflict(self, payload):
        """The key of another item that already holds this deal and period (a different quote for the same period), or None."""
        k = self.slots.get((payload["deal_id"], payload["period_no"]))
        return k if k is not None and k != payload["idempotency_key"] else None

    def enqueue(self, payload, now):
        """One item per key. A second enqueue of the same key does nothing. With sender.lookup_before_first_send the first step is a lookup,
        so a queue that was lost while finance kept its invoices adopts them instead of sending them again."""
        key = payload["idempotency_key"]
        if key in self.items:
            return False
        item = SendItem(payload, now)
        item.ambiguous = bool(self.cfg.get("lookup_before_first_send", False))
        self.items[key] = self._open[key] = item
        self.slots[(item.deal_id, item.period_no)] = key
        self._save(item)
        return True

    def backoff(self, attempts):
        c = self.cfg
        return timedelta(minutes=min(c["backoff_cap_minutes"], c["backoff_base_minutes"] * c["backoff_factor"] ** (attempts - 1)))

    def step(self, now):
        for item in list(self._open.values()):
            if item.state == "pending" and item.next_at <= now:
                self._attempt(item, now)
                self.stats["max_attempts_seen"] = max(self.stats["max_attempts_seen"], item.attempts)
                self._refresh(item)

    def _refresh(self, item):
        if item.waiting():
            self._open[item.key] = item
        else:
            self._open.pop(item.key, None)

    def _log(self, now, failed):
        self.call_log.append((now, failed))
        self._call_times.append(now)

    def _fail(self, item, now, why):
        item.attempts += 1
        item.last_error = why
        if item.attempts >= self.cfg["max_attempts"]:
            item.state, item.dead_reason = "dead", "retries_exhausted"
            self.stats["dead_lettered"] += 1
        else:
            item.next_at = now + self.backoff(item.attempts)

    def _done(self, item, inv, now, how):
        item.state, item.sent_at, item.finance_id, item.created_at, item.how = "sent", now, inv["invoice_id"], inv["created_at"], how
        item.ambiguous = item.attempting = False
        self._save(item)

    def _attempt(self, item, now):
        if item.ambiguous:
            try:
                found = self.finance.list_invoices(now, idempotency_key=item.key)
            except (Timeout, Unavailable) as e:
                self._log(now, True)
                self._fail(item, now, f"lookup failed: {type(e).__name__}")
                self._save(item)
                return
            self._log(now, False)
            if found:
                self._done(item, found[0], now, "found_by_key")
                return
            item.ambiguous = False        # confirmed: nothing was created
        if self.guard is not None:        # re-validate the deal at send time: a change since it was ready stops the send
            reason = self.guard(item, now)
            if reason:
                item.state, item.dead_reason, item.last_error = "dead", f"changed:{reason}", reason
                self._save(item)
                return
        item.attempting = True            # written before the call: if the process dies now, the restart does a lookup first
        self._save(item)
        self._kill("before_call", item)
        try:
            inv = self.finance.create_invoice(item.payload, item.key, now)
        except Rejected as e:
            self._log(now, False)         # finance answered, so the link works
            item.state, item.dead_reason, item.last_error, item.attempting = "dead", f"rejected:{e.reason}", e.reason, False
            self._save(item)
            return
        except Unavailable:
            self._log(now, True)
            item.attempting = False
            self._fail(item, now, "Unavailable")
            self._save(item)
            return
        except Timeout:
            self._log(now, True)
            item.attempting = False
            item.ambiguous = True
            self._fail(item, now, "Timeout")
            self._save(item)
            return
        self._kill("after_call", item)    # finance has the invoice, the local record does not
        self._log(now, False)
        self._done(item, inv, now, "found_by_key" if inv.get("replayed") else "created")
        self._kill("after_write", item)

    def redrive(self, now):
        """Give dead items that ran out of attempts a fresh budget, up to max_redrives each. Rejected items are never redriven."""
        n = 0
        for item in self.items.values():
            if item.state == "dead" and item.dead_reason == "retries_exhausted" and item.redrives < self.max_redrives:
                item.state, item.attempts, item.next_at, item.dead_reason = "pending", 0, now, ""
                item.redrives += 1
                self._save(item)
                self._refresh(item)
                n += 1
        return n

    # ---- what the monitor reads ----
    def queue_age_minutes(self, now):
        ages = [(now - i.enqueued_at).total_seconds() / 60 for i in self._open.values()]
        return max(ages) if ages else 0.0

    def error_rate(self, now, window_minutes):
        lo = now - timedelta(minutes=window_minutes)
        calls = [failed for _, failed in self.call_log[bisect_right(self._call_times, lo):bisect_right(self._call_times, now)]]
        return (sum(calls) / len(calls) if calls else 0.0), len(calls)

    def queue_states(self):
        """Key to the named queue an unsent item sits in: pending, dead_retries_exhausted or dead_rejected. Sent items are left out."""
        return {k: (i.dead_label() if i.state == "dead" else i.state) for k, i in self.items.items() if i.state != "sent"}

    def counts(self):
        out = {"pending": 0, "sent": 0, "dead_retries_exhausted": 0, "dead_rejected": 0, "dead_changed": 0}
        for i in self.items.values():
            if i.state == "dead":
                out[i.dead_label()] += 1
            else:
                out[i.state] += 1
        return out
