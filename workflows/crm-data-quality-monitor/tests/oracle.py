"""A second implementation of the simple field rules, written separately from dqmon.scan. Used only by tests.
It takes plain dicts and returns the set of (rule, record) pairs it expects to be open."""
from datetime import date

STAGES = ["Discovery", "Qualified", "Solution Fit", "Proposal", "Negotiation"]


def _d(s):
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def expected(state, day, stale_days=30, lo=100, hi=1_000_000):
    out = set()
    active = {u for u, r in state.users.items() if r["active"] == "true"}
    won = {d["account_id"] for d in state.deals.values() if d["outcome"] == "won"}
    dm = {c["account_id"] for c in state.contacts.values() if c["is_decision_maker"] == "true"}
    for a, r in state.accounts.items():
        if r["owner_id"] not in active:
            out.add(("ACC-OWNER-INACTIVE", a))
        if r["lifecycle"] == "customer" and a not in won:
            out.add(("ACC-CUSTOMER-NO-WON", a))
        if r["lifecycle"] != "customer" and a in won:
            out.add(("ACC-WON-NOT-CUSTOMER", a))
    for c, r in state.contacts.items():
        if r["account_id"] not in state.accounts:
            out.add(("CON-NO-ACCOUNT", c))
    for e, r in state.enrol.items():
        if r["status"] == "active":
            c = state.contacts.get(r["contact_id"])
            if c and (c["do_not_contact"] == "true" or state.accounts.get(c["account_id"], {}).get("do_not_contact") == "true"):
                out.add(("CON-DNC-IN-SEQUENCE", e))
    for d, r in state.deals.items():
        if r["outcome"] != "open":
            continue
        i = STAGES.index(r["stage"])
        raw = r["amount_eur"].strip()
        if not raw:
            if i >= STAGES.index("Proposal"):
                out.add(("DEAL-NO-AMOUNT", d))
        else:
            try:
                v = float(raw)
            except ValueError:
                v = None
            if v is not None and v <= 0:
                out.add(("DEAL-AMOUNT-ZERO", d))
            elif v is None or v < lo or v > hi:
                out.add(("DEAL-AMOUNT-ABSURD", d))
        cd = _d(r["close_date"])
        if cd is None:
            out.add(("DEAL-NO-CLOSE-DATE", d))
        elif (day - cd).days > 0:
            out.add(("DEAL-CLOSE-DATE-PAST", d))
        if i >= STAGES.index("Solution Fit") and r["next_step"].strip() == "":
            out.add(("DEAL-NO-NEXT-STEP", d))
        if r["stage"] == "Negotiation" and r["account_id"] not in dm:
            out.add(("DEAL-NO-DECISION-MAKER", d))
        if r["owner_id"] not in active:
            out.add(("DEAL-OWNER-INACTIVE", d))
        la = _d(r["last_activity_date"])
        if la is None or (day - la).days > stale_days:
            out.add(("DEAL-STALE", d))
    return out


RULES = {"ACC-OWNER-INACTIVE", "ACC-CUSTOMER-NO-WON", "ACC-WON-NOT-CUSTOMER", "CON-NO-ACCOUNT", "CON-DNC-IN-SEQUENCE", "DEAL-NO-AMOUNT",
         "DEAL-AMOUNT-ABSURD", "DEAL-AMOUNT-ZERO", "DEAL-NO-CLOSE-DATE", "DEAL-CLOSE-DATE-PAST", "DEAL-NO-NEXT-STEP", "DEAL-NO-DECISION-MAKER",
         "DEAL-OWNER-INACTIVE", "DEAL-STALE"}
