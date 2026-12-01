"""Sender that is safe to retry. Idempotency keys, bounded retries with backoff on a simulated clock, a dead-letter queue.

The rule for a lost response: after any ambiguous outcome (a timeout), the next step is a lookup by key in finance, never a blind
resend. A redrive from the dead-letter queue starts the same way. Nothing here sleeps; the caller passes `now`.
"""
from bisect import bisect_right
from datetime import timedelta

from .finance_stub import Rejected, Timeout, Unavailable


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

    def waiting(self):
        """Not yet in finance and not waiting for a person: pending, or dead and waiting for the daily redrive."""
        return self.state == "pending" or (self.state == "dead" and self.dead_reason == "retries_exhausted")


class Sender:
    def __init__(self, finance, cfg):
        self.finance, self.cfg = finance, cfg["sender"]
        self.max_redrives = cfg["dlq"]["max_redrives"]
        self.items = {}
        self._open = {}               # items not yet sent and not waiting for a person: what step and the monitor look at
        self.call_log = []            # (time, failed) for every finance call the sender made
        self.stats = {"dead_lettered": 0, "max_attempts_seen": 0}     # dead_lettered: items that ran out of attempts, once per time they did, redrives included
        self._call_times = []

    def enqueue(self, payload, now):
        """One item per key. A second enqueue of the same key does nothing."""
        key = payload["idempotency_key"]
        if key in self.items:
            return False
        self.items[key] = self._open[key] = SendItem(payload, now)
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
        item.ambiguous = False

    def _attempt(self, item, now):
        if item.ambiguous:
            try:
                found = self.finance.list_invoices(now, idempotency_key=item.key)
            except (Timeout, Unavailable) as e:
                self._log(now, True)
                self._fail(item, now, f"lookup failed: {type(e).__name__}")
                return
            self._log(now, False)
            if found:
                self._done(item, found[0], now, "found_by_key")
                return
            item.ambiguous = False        # confirmed: nothing was created
        try:
            inv = self.finance.create_invoice(item.payload, item.key, now)
        except Rejected as e:
            self._log(now, False)         # finance answered, so the link works
            item.state, item.dead_reason, item.last_error = "dead", f"rejected:{e.reason}", e.reason
            return
        except Unavailable:
            self._log(now, True)
            self._fail(item, now, "Unavailable")
            return
        except Timeout:
            self._log(now, True)
            item.ambiguous = True
            self._fail(item, now, "Timeout")
            return
        self._log(now, False)
        self._done(item, inv, now, "created")

    def redrive(self, now):
        """Give dead items that ran out of attempts a fresh budget, up to max_redrives each. Rejected items are never redriven."""
        n = 0
        for item in self.items.values():
            if item.state == "dead" and item.dead_reason == "retries_exhausted" and item.redrives < self.max_redrives:
                item.state, item.attempts, item.next_at, item.dead_reason = "pending", 0, now, ""
                item.redrives += 1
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
        return {k: (("dead_rejected" if i.dead_reason.startswith("rejected") else "dead_retries_exhausted") if i.state == "dead" else i.state)
                for k, i in self.items.items() if i.state != "sent"}

    def counts(self):
        out = {"pending": 0, "sent": 0, "dead_retries_exhausted": 0, "dead_rejected": 0}
        for i in self.items.values():
            if i.state == "dead":
                out["dead_rejected" if i.dead_reason.startswith("rejected") else "dead_retries_exhausted"] += 1
            else:
                out[i.state] += 1
        return out
