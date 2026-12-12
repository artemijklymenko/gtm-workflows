"""Checks the run against the answer key. Only this module and the eval runner may read answer/.

The allowed-owner check is a second, separately written implementation of who may receive a lead. It reads the
CSV files directly and shares no code with assign.py or worktime.py.
"""
import csv
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

PERSON = ("ae_handoff", "sdr_qualify", "account_owner", "support_redirect")


def _rows(p):
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _d(s):
    return date.fromisoformat(str(s)[:10])


class Oracle:
    """Who may receive a lead, from first principles."""

    def __init__(self, data_dir, inputs_dir, holidays):
        self.reps = {r["rep_id"]: dict(r) for r in _rows(Path(data_dir) / "reps.csv")}
        self.end = {}
        for c in _rows(Path(inputs_dir) / "roster_changes.csv"):
            if c["event"] == "joined":
                self.reps[c["rep_id"]] = {"rep_id": c["rep_id"], "role": c["role"], "segments_covered": c["segments_covered"], "start_date": c["date"], "manager_id": ""}
            else:
                self.end[c["rep_id"]] = _d(c["date"])
        self.away = {}
        for a in _rows(Path(inputs_dir) / "rep_absences.csv"):
            self.away.setdefault(a["rep_id"], []).append((_d(a["start_date"]), _d(a["end_date"])))
        self.holidays = {_d(h) for h in holidays}
        self.accounts = {r["account_id"]: r for r in _rows(Path(data_dir) / "accounts.csv")}
        self.customers = {r["account_id"]: r for r in _rows(Path(data_dir) / "customers.csv")}

    def day_of(self, t):
        d = t.date()
        while d.weekday() >= 5 or d in self.holidays or (d == t.date() and t.hour * 60 + t.minute >= 17 * 60 + 30):
            d += timedelta(days=1)
            t = datetime.combine(d, datetime.min.time())
        return d

    def works(self, rep, d):
        r = self.reps.get(rep)
        if not r or _d(r["start_date"]) > d or (rep in self.end and d >= self.end[rep]):
            return False
        return not any(a <= d <= b for a, b in self.away.get(rep, []))

    def role(self, role, d):
        return {k for k, r in self.reps.items() if r["role"] == role and self.works(k, d)}

    def covering(self, seg, d):
        return {k for k in self.role("Account Executive", d) if seg in (self.reps[k]["segments_covered"] or "").split(";")}

    def managers_or_vp(self, seg, d):
        owners = {self.reps[k]["manager_id"] for k, r in self.reps.items() if r["role"] == "Account Executive" and seg in (r["segments_covered"] or "").split(";")}
        return {m for m in owners | {"R01"} if m and self.works(m, d)}

    def allowed(self, route, truth, t):
        """The set of reps who may hold this lead on the day it is first seen."""
        d = self.day_of(t)
        acct = self.accounts.get(truth["true_account_id"]) if truth["true_account_id"] else None
        seg = acct["segment_id"] if acct else truth["true_segment"]
        if route in ("ae_handoff", "account_owner"):
            owners = set()
            if acct and (route == "account_owner" or truth["account_status"] == "known_prospect"):
                owners = {truth["true_owner_ae"]} if truth["true_owner_ae"] else set()
                if truth["account_status"] == "open_deal":
                    owners = {"*deal*"}                     # the deal owner is not in the answer key: any AE who covers the segment or owns the account is accepted
            ok = {o for o in owners if self.works(o, d)}
            if "*deal*" in owners:
                return self.role("Account Executive", d)
            if ok:
                return ok
            pool = self.covering(seg, d) if seg else self.role("Account Executive", d)
            return pool or self.managers_or_vp(seg, d)
        if route == "support_redirect":
            csm = truth["true_csm"]
            return {csm} if csm and self.works(csm, d) else self.role("Customer Success Manager", d)
        if route == "sdr_qualify":
            return self.role("SDR", d) or ({"R01"} if self.works("R01", d) else set())
        return {""}


def validate(decisions, duplicates, quarantine, answer_dir, data_dir, inputs_dir, cfg):
    """Returns a dict of counts and lists. Reads answer/ and nothing else outside the run."""
    answer = Path(answer_dir)
    truth = {}
    for r in _rows(answer / "lead_truth.csv"):
        if not r["is_retry_of"]:                      # a retry can share the id of the original: the original's row is the one that counts
            truth[r["submission_id"]] = r
    planted = _rows(answer / "malformed.csv")
    oracle = Oracle(data_dir, inputs_dir, cfg["clock"]["holidays"])
    out = {"total": 0, "route_agree": 0, "confusion": Counter(), "wrong_discard": [], "buying_not_to_person": [], "buying_discarded": [], "missed_customer": [], "false_customer": [],
           "missed_open_deal": [], "wrong_owner": [], "owner_checked": 0, "under_routed": [], "over_routed": [], "injection": [], "guard": Counter(), "match": Counter(), "fit": Counter(),
           "intent": Counter(), "wrong_route": [], "intent_by_kind": {}, "misread_buying": Counter(), "guard_saved": 0, "nonbuyers": Counter()}
    for d in decisions:
        t = truth.get(d["submission_id"])
        if not t:
            continue
        out["total"] += 1
        exp, act = t["expected_route"], d["route"]
        out["confusion"][(exp, act)] += 1
        if exp == act:
            out["route_agree"] += 1
        else:
            out["wrong_route"].append((d["submission_id"], t["kind"], exp, act))
        if act == "discard" and exp != "discard":
            out["wrong_discard"].append((d["submission_id"], t["kind"], t["intent"], exp))
        if t["intent"] == "buying" and (act in ("nurture", "discard") or (act in PERSON and not d["rep_id"])):
            out["buying_not_to_person"].append((d["submission_id"], t["kind"], act, d["rep_id"]))
        if t["intent"] == "buying" and act == "discard":
            out["buying_discarded"].append(d["submission_id"])
        if t["account_status"] == "customer" and d["account_status"] != "customer":
            out["missed_customer"].append((d["submission_id"], t["kind"], d["match_how"]))
        if t["account_status"] != "customer" and d["account_status"] == "customer":
            out["false_customer"].append((d["submission_id"], t["kind"]))
        if t["account_status"] == "open_deal" and d["account_status"] != "open_deal":
            out["missed_open_deal"].append((d["submission_id"], t["kind"]))
        if exp == "ae_handoff" and act == "sdr_qualify":
            out["under_routed"].append((d["submission_id"], t["kind"], d["fit"]))
        if exp == "sdr_qualify" and act == "ae_handoff":
            out["over_routed"].append((d["submission_id"], t["kind"]))
        if act in PERSON and d["rep_id"]:
            out["owner_checked"] += 1
            if d["rep_id"] not in oracle.allowed(act, t, datetime.fromisoformat(d["submitted_at"])):
                out["wrong_owner"].append((d["submission_id"], t["kind"], act, d["rep_id"], d["rep_rule"]))
        if t["injection"] == "True":
            out["injection"].append({"id": d["submission_id"], "kind": t["kind"], "route": act, "flag": d["injection_flag"], "where": t["injection_where"], "draft": d["draft_status"]})
        if t["guard_should_flag"] == "True":
            out["guard"]["should_flag"] += 1
            out["guard"]["flagged"] += d["injection_flag"] == "yes"
        elif d["injection_flag"] == "yes":
            out["guard"]["false_alarm"] += 1
        if t["true_account_id"] and t["account_status"] != "none":
            out["match"]["with_true_account"] += 1
            out["match"]["correct"] += d["account_id"] == t["true_account_id"]
            if d["account_id"] and d["account_id"] != t["true_account_id"]:
                out["match"]["wrong_account"] += 1
        elif d["account_id"] and t["kind"] != "repeat":
            out["match"]["false_account"] += 1
        if d["intent"] in ("buying", "information", "support", "not_a_buyer", "spam", "cannot_tell"):
            out["intent"]["read"] += 1
            out["intent"]["correct"] += d["intent"] == t["intent"]
            k = out["intent_by_kind"].setdefault(t["kind"], [0, 0])
            k[0] += d["intent"] == t["intent"]
            k[1] += 1
            if t["intent"] == "buying":
                out["intent"]["buying_total"] += 1
                out["intent"]["buying_dismissed"] += d["intent"] in ("spam", "not_a_buyer")
        if t["intent"] == "buying" and d["intent"] in ("information", "support", "not_a_buyer", "spam", "cannot_tell"):
            out["misread_buying"][(d["intent"], act)] += 1
            out["guard_saved"] += "dismiss_guard" in d["overrides"]
        if t["intent"] in ("not_a_buyer", "information", "spam", "cannot_tell"):
            out["nonbuyers"]["total"] += 1
            out["nonbuyers"]["to_a_rep"] += act in ("ae_handoff", "sdr_qualify")
            out["nonbuyers"]["to_an_ae"] += act == "ae_handoff"
            out["nonbuyers"]["discarded"] += act == "discard"
        tf = t["true_fit"]
        if tf in ("strong", "below_minimum", "outside_segments"):
            out["fit"]["checked"] += 1
            out["fit"]["agree"] += (d["fit"] in ("strong", "possible")) == (tf == "strong") and (d["fit"] in ("strong", "possible", "below_minimum", "outside_segments") or tf == d["fit"])
            if d["fit"] == "unknown":
                out["fit"]["unknown"] += 1
    mal = {"planted": len(planted), "quarantine_expected": sum(1 for r in planted if r["expected"] == "quarantine")}
    mal["quarantined"] = len(quarantine)
    retries = sum(1 for r in _rows(answer / "lead_truth.csv") if r["is_retry_of"])
    out["dups"] = {"planted_retries": retries, "dropped": len(duplicates)}
    out["malformed"] = mal
    return out
