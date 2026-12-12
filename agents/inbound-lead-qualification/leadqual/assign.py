"""Step 6b: who gets the lead. Account ownership first, then segment coverage, then a fair rotation that skips reps who are out."""
from datetime import datetime, timedelta
from statistics import median

OWNER_FIRST = ("ae_handoff", "account_owner")


class Assigner:
    def __init__(self, crm, cal, cfg):
        self.crm, self.cal = crm, cal
        self.window = timedelta(days=cfg["routing"]["rotation_window_days"])
        self.history = {}
        self.last = {}

    # ---- fairness ----------------------------------------------------------------------------------------------

    def _raw(self, rep_id, t):
        return sum(1 for x in self.history.get(rep_id, []) if t - self.window <= x <= t)

    def load(self, rep_id, t, pool):
        """Assignments in the trailing window. A rep in post for less than the window counts as at least the peer median."""
        raw = self._raw(rep_id, t)
        rep = self.crm.reps[rep_id]
        if datetime.combine(rep.start, datetime.min.time()) > t - self.window:
            peers = [self._raw(p, t) for p in pool if p != rep_id]
            if peers:
                return max(raw, int(median(peers)))
        return raw

    def pick(self, pool, t):
        return sorted(pool, key=lambda r: (self.load(r, t, pool), self.last.get(r, datetime.min), r))[0]

    def record(self, rep_id, t):
        self.history.setdefault(rep_id, []).append(t)
        self.last[rep_id] = t

    # ---- pools -------------------------------------------------------------------------------------------------

    def _in_work(self, rep_ids, day):
        return [r for r in rep_ids if self.cal.rep_day(r, day)]

    def coverage(self, segment_id, day):
        ae = [r.rep_id for r in self.crm.by_role("Account Executive") if segment_id in r.segments]
        return self._in_work(ae, day)

    def _managers(self, segment_id, day):
        ids = {self.crm.reps[r.rep_id].manager_id for r in self.crm.by_role("Account Executive") if segment_id in r.segments}
        return self._in_work(sorted(i for i in ids if i) + ["R01"], day)

    def _owner_state(self, owner, day):
        if not owner or owner not in self.crm.reps:
            return None, "no owner on record"
        if not self.crm.employed(owner, day):
            return None, "owner has left"
        if self.crm.absent(owner, day) or not self.cal.company_day(day):
            return None, "owner is out"
        return owner, "account owner"

    # ---- the decision ------------------------------------------------------------------------------------------

    def assign(self, route, t, day, match, segment_id, sticky=None):
        """Returns {rep_id, rule, reason}. rep_id is '' for routes that go to no one (nurture, discard) or when no one is in work."""
        notes = []
        if route in ("nurture", "discard"):
            return {"rep_id": "", "rule": "none", "reason": "no rep: " + route}
        if sticky and self.cal.rep_day(sticky, day):
            self.record(sticky, t)
            return {"rep_id": sticky, "rule": "sticky", "reason": "repeat of an earlier lead: same rep"}
        if route in OWNER_FIRST and match.get("account_id"):
            owner = match["deal_owner"] if match["status"] == "open_deal" and match.get("deal_owner") else match["owner_ae"]
            rep, why = self._owner_state(owner, day)
            if rep:
                self.record(rep, t)
                return {"rep_id": rep, "rule": "owner", "reason": why}
            notes.append(why)
        if route in OWNER_FIRST:
            seg = segment_id or match.get("segment_id") or ""
            pool = self.coverage(seg, day) if seg else self._in_work([r.rep_id for r in self.crm.by_role("Account Executive")], day)
            rule = "coverage" if seg else "rotation"
            if pool:
                rep = self.pick(pool, t)
                self.record(rep, t)
                why = "; ".join(notes + [f"segment coverage {seg}" if seg else "no segment known: any AE"])
                return {"rep_id": rep, "rule": rule if not notes else "coverage_fallback", "reason": why}
            mgrs = self._managers(seg, day)
            if mgrs:
                rep = self.pick(mgrs, t)
                self.record(rep, t)
                return {"rep_id": rep, "rule": "manager", "reason": "; ".join(notes + ["no covering AE in work: manager"])}
            return {"rep_id": "", "rule": "unassigned", "reason": "; ".join(notes + ["no one in work"])}
        if route == "support_redirect":
            csm = match.get("csm")
            if csm and self.cal.rep_day(csm, day):
                self.record(csm, t)
                return {"rep_id": csm, "rule": "owner", "reason": "customer's CSM"}
            pool = self._in_work([r.rep_id for r in self.crm.by_role("Customer Success Manager")], day)
            if pool:
                rep = self.pick(pool, t)
                self.record(rep, t)
                return {"rep_id": rep, "rule": "rotation", "reason": "CSM rotation" + (": customer's CSM is out" if csm else ": no account matched")}
            return {"rep_id": "", "rule": "unassigned", "reason": "no CSM in work"}
        pool = self._in_work([r.rep_id for r in self.crm.by_role("SDR")], day)
        if pool:
            rep = self.pick(pool, t)
            self.record(rep, t)
            return {"rep_id": rep, "rule": "rotation", "reason": "SDR rotation"}
        if self.cal.rep_day("R01", day):
            self.record("R01", t)
            return {"rep_id": "R01", "rule": "manager", "reason": "no SDR in work: VP Sales"}
        return {"rep_id": "", "rule": "unassigned", "reason": "no one in work"}
