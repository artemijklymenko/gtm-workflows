"""Stage 6: routing and the daily cap. Overflow goes to a digest and is never dropped."""
from collections import defaultdict
from datetime import datetime, timedelta


class Router:
    def __init__(self, ctx, cfg):
        self.ctx = ctx
        self.r = cfg["routing"]
        self.instant = defaultdict(int)    # (rep, day) -> individual alerts so far
        self.digest = defaultdict(int)     # (rep, day) -> overflow items so far

    def available(self, rep, day):
        return bool(rep) and rep in self.ctx.reps and self.ctx.rep_state(rep, day) == ""

    def load(self, rep, day):
        return self.instant[(rep, day)] + self.digest[(rep, day)]

    def pick_receiver(self, acct, day):
        """Return (receiver or '', reason). Reason is '' when the owner receives it."""
        a = self.ctx.accounts[acct]
        owner = a["owner"]
        if owner and self.available(owner, day):
            return owner, ""
        if not owner:
            reason = "no_owner"
        else:
            reason = "owner_on_leave" if self.ctx.rep_state(owner, day) == "leave" else "owner_left"
        for step in self.r["fallback_order"]:
            if step == "covering_ae_least_loaded":
                cover = [r for r in self.ctx.segment_aes.get(a["segment"], []) if r != owner and self.available(r, day)]
                if cover:
                    return min(cover, key=lambda r: (self.load(r, day), r)), reason
            if step == "manager" and owner:
                mgr = self.ctx.reps[owner]["manager"]
                if self.available(mgr, day):
                    return mgr, reason
        return "", "unrouted"

    def route(self, acct, day):
        """Decide receiver and delivery. Returns dict(receiver, owner, reason, delivery)."""
        receiver, reason = self.pick_receiver(acct, day)
        owner = self.ctx.accounts[acct]["owner"]
        if not receiver:
            return {"receiver": "", "owner": owner, "reason": "unrouted", "delivery": "unrouted"}
        if self.instant[(receiver, day)] < self.r["daily_cap"]:
            self.instant[(receiver, day)] += 1
            delivery = "instant"
        else:
            self.digest[(receiver, day)] += 1
            delivery = "digest"
            reason = (reason + ";" if reason else "") + "cap_overflow"
        return {"receiver": receiver, "owner": owner, "reason": reason, "delivery": delivery}


def digest_delivery_time(arrived, hour):
    """08:00 on the next weekday after the arrival date."""
    d = arrived.date() + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return datetime(d.year, d.month, d.day, hour, 0, 0)
