"""Field-level rules. One pass over the CRM state gives a list of findings. Pure: no state is changed."""
import hashlib
from datetime import date

from . import textnorm as tn


def fid(rule_id, record):
    """Stable finding id: the same rule on the same record gives the same id on every day."""
    return "F" + hashlib.sha1(f"{rule_id}|{record}".encode()).hexdigest()[:10]


def pdate(s):
    try:
        return date.fromisoformat((s or "").strip())
    except ValueError:
        return None


def parse_amount(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return float("nan")


class Router:
    """Decides who gets a finding. Role AE: the record owner. Sales Manager: the owner's manager. SDR: the sequence owner.
    RevOps: the RevOps Lead. An owner who is gone or unknown passes the finding to their manager, then to RevOps."""

    def __init__(self, state):
        self.users = state.users
        self.revops = next((u["rep_id"] for u in sorted(state.users.values(), key=lambda u: u["rep_id"]) if u["role"] == "RevOps Lead"), "")

    def active(self, uid):
        u = self.users.get(uid)
        return bool(u) and u["active"] == "true"

    def effective(self, uid):
        if self.active(uid):
            return uid
        u = self.users.get(uid)
        if u and self.active(u["manager_id"]):
            return u["manager_id"]
        return self.revops

    def manager_of(self, uid):
        u = self.users.get(uid)
        if u and self.active(u["manager_id"]):
            return u["manager_id"]
        return self.revops

    def route(self, role, owner):
        if role == "RevOps":
            return self.revops
        if role == "Sales Manager":
            return self.manager_of(owner)
        return self.effective(owner)


def scan_fields(state, cfg, rules, day):
    """All rules except duplicate pairs. Returns a list of dicts."""
    out = []
    router = Router(state)
    th, sr = cfg["thresholds"], cfg["stage_rules"]
    stages = cfg["stages"]
    s_idx = {s: i for i, s in enumerate(stages)}

    def add(rule, obj, rec, owner, detail, score_obj=None, score_rec=None):
        r = rules[rule]
        out.append({"finding_id": fid(rule, rec), "rule_id": rule, "object": obj, "record": rec,
                    "score_object": score_obj or obj, "score_record": score_rec or rec, "severity": r["severity"],
                    "owner": router.route(r["owner_role"], owner), "detail": detail})

    won_accts, deals_of = set(), {}
    for d in state.deals.values():
        deals_of.setdefault(d["account_id"], []).append(d)
        if d["outcome"] == "won":
            won_accts.add(d["account_id"])
    dm_accts = {c["account_id"] for c in state.contacts.values() if c["is_decision_maker"] == "true"}

    for a in sorted(state.accounts):
        r = state.accounts[a]
        o = r["owner_id"]
        if r["country"]:
            c = tn.canonical("country", r["country"])
            if c != r["country"]:
                add("ACC-COUNTRY-VARIANT", "account", a, o, f"country {r['country']!r}" + ("" if c else ", not in the map"))
        if r["industry"]:
            c = tn.canonical("industry", r["industry"])
            if c != r["industry"]:
                add("ACC-INDUSTRY-VARIANT", "account", a, o, f"industry {r['industry']!r}" + ("" if c else ", not in the map"))
        if r["city"] != tn.city_clean(r["city"]):
            add("ACC-CITY-FORMAT", "account", a, o, f"city {r['city']!r}")
        nm = r["name"]
        if nm != tn.collapse(nm) or nm.isupper() or nm.islower():
            add("ACC-NAME-FORMAT", "account", a, o, f"name {nm!r}")
        if not tn.phone_ok(r["phone"]):
            add("ACC-PHONE-FORMAT", "account", a, o, f"phone {r['phone']!r}")
        if not router.active(o):
            add("ACC-OWNER-INACTIVE", "account", a, o, f"owner {o or 'blank'} is " + ("deactivated" if o in state.users else "not a known user"))
        if r["lifecycle"] == "customer" and a not in won_accts:
            add("ACC-CUSTOMER-NO-WON", "account", a, o, "marked customer, no closed-won deal")
        if r["lifecycle"] != "customer" and a in won_accts:
            add("ACC-WON-NOT-CUSTOMER", "account", a, o, "closed-won deal, not marked customer")

    for c in sorted(state.contacts):
        r = state.contacts[c]
        acc = state.accounts.get(r["account_id"])
        o = acc["owner_id"] if acc else ""
        if not acc:
            add("CON-NO-ACCOUNT", "contact", c, o, "no account" if not r["account_id"] else f"account {r['account_id']} not found")
        e = r["email"]
        if e.strip():
            if not tn.email_ok(e):
                add("CON-EMAIL-MALFORMED", "contact", c, o, f"email {e!r}")
            elif e != tn.email_clean(e):
                add("CON-EMAIL-FORMAT", "contact", c, o, f"email {e!r}")
        if not tn.phone_ok(r["phone"]):
            add("CON-PHONE-FORMAT", "contact", c, o, f"phone {r['phone']!r}")
        if r["country"]:
            cc = tn.canonical("country", r["country"])
            if cc != r["country"]:
                add("CON-COUNTRY-VARIANT", "contact", c, o, f"country {r['country']!r}" + ("" if cc else ", not in the map"))

    for e in sorted(state.enrol):
        en = state.enrol[e]
        if en["status"] != "active":
            continue
        con = state.contacts.get(en["contact_id"])
        if not con:
            continue
        acc = state.accounts.get(con["account_id"])
        if con["do_not_contact"] == "true" or (acc and acc["do_not_contact"] == "true"):
            add("CON-DNC-IN-SEQUENCE", "enrolment", e, en["owner_id"], f"{en['contact_id']} in {en['sequence']} is do-not-contact",
                "contact", en["contact_id"])

    for d in sorted(state.deals):
        r = state.deals[d]
        if r["outcome"] != "open":
            continue
        o, stage = r["owner_id"], r["stage"]
        si = s_idx.get(stage, -1)
        amt = parse_amount(r["amount_eur"])
        if amt is None:
            if si >= s_idx[sr["amount_required_from"]]:
                add("DEAL-NO-AMOUNT", "deal", d, o, f"no amount at {stage}")
        elif amt != amt:
            add("DEAL-AMOUNT-ABSURD", "deal", d, o, f"amount {r['amount_eur']!r} is not a number")
        elif amt <= 0:
            add("DEAL-AMOUNT-ZERO", "deal", d, o, f"amount {amt:,.0f}")
        elif amt < th["amount_min_eur"] or amt > th["amount_max_eur"]:
            add("DEAL-AMOUNT-ABSURD", "deal", d, o, f"amount {amt:,.0f}")
        cd = pdate(r["close_date"])
        if not r["close_date"].strip():
            add("DEAL-NO-CLOSE-DATE", "deal", d, o, "no close date")
        elif cd is None:
            add("DEAL-NO-CLOSE-DATE", "deal", d, o, f"unreadable close date {r['close_date']!r}")
        elif cd < day:
            add("DEAL-CLOSE-DATE-PAST", "deal", d, o, f"close date {cd} is {(day - cd).days} days ago")
        if si >= s_idx[sr["next_step_required_from"]] and not r["next_step"].strip():
            add("DEAL-NO-NEXT-STEP", "deal", d, o, f"no next step at {stage}")
        if stage == sr["decision_maker_required_at"] and r["account_id"] not in dm_accts:
            add("DEAL-NO-DECISION-MAKER", "deal", d, o, "no contact on the account is a decision maker")
        if not router.active(o):
            add("DEAL-OWNER-INACTIVE", "deal", d, o, f"owner {o or 'blank'} is " + ("deactivated" if o in state.users else "not a known user"))
        la = pdate(r["last_activity_date"])
        if la is None:
            add("DEAL-STALE", "deal", d, o, "no activity date")
        elif (day - la).days > th["stale_days"]:
            add("DEAL-STALE", "deal", d, o, f"last activity {(day - la).days} days ago")
    return out
