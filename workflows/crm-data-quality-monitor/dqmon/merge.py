"""Merge plans, their application and the checks after a merge. A plan is never applied without an approved row."""
import hashlib
import json

from . import textnorm as tn

ACCOUNT_FIELDS = ["name", "domain", "city", "country", "industry", "phone", "segment_id", "employees", "owner_id"]
CONTACT_FIELDS = ["name", "role_label", "email", "phone", "country"]


def plan_id(obj, a, b):
    return "MP-" + hashlib.sha1(f"{obj}|{a}|{b}".encode()).hexdigest()[:8]


def _filled(row, fields):
    return sum(1 for f in fields if str(row.get(f, "")).strip())


def _pick_survivor(keys, a, b):
    """keys: list of (label, value_a, value_b, higher_wins). Returns (survivor, reason)."""
    for label, va, vb in keys:
        if va != vb:
            return (a, label) if va > vb else (b, label)
    return (min(a, b), "lower id")


def make_account_plan(state, a, b, score):
    ra, rb = state.accounts[a], state.accounts[b]

    def open_deals(i):
        return sum(1 for d in state.deals.values() if d["account_id"] == i and d["outcome"] == "open")

    keys = [("has the open deal", open_deals(a), open_deals(b)),
            ("most recent activity", ra["last_activity_date"], rb["last_activity_date"]),
            ("most complete", _filled(ra, ACCOUNT_FIELDS), _filled(rb, ACCOUNT_FIELDS))]
    s, reason = _pick_survivor(keys, a, b)
    x = b if s == a else a
    rs, rx = state.accounts[s], state.accounts[x]
    winners, lost = {}, []
    for f in ACCOUNT_FIELDS:
        vs, vx = rs[f].strip(), rx[f].strip()
        win = vs if vs else vx
        winners[f] = {"value": win, "from": s if vs else x}
        if vx and vs and tn.key(vx) != tn.key(vs):
            lost.append({"field": f, "lost_value": rx[f]})
    winners["do_not_contact"] = {"value": "true" if "true" in (rs["do_not_contact"], rx["do_not_contact"]) else "false", "from": "either"}
    winners["lifecycle"] = {"value": "customer" if "customer" in (rs["lifecycle"], rx["lifecycle"]) else rs["lifecycle"], "from": "either"}
    winners["created_date"] = {"value": min(rs["created_date"], rx["created_date"]), "from": "earliest"}
    winners["last_activity_date"] = {"value": max(rs["last_activity_date"], rx["last_activity_date"]), "from": "latest"}
    cons = sorted(c for c, r in state.contacts.items() if r["account_id"] == x)
    deals = sorted(d for d, r in state.deals.items() if r["account_id"] == x)
    enr = sorted(e for e, r in state.enrol.items() if r["contact_id"] in set(cons))
    flags = []
    if "true" in (rs["do_not_contact"], rx["do_not_contact"]):
        flags.append("do-not-contact survives")
    if rs["owner_id"] != rx["owner_id"] and rx["owner_id"]:
        flags.append("owner conflict")
    if tn.key(rs["country"]) != tn.key(rx["country"]):
        flags.append("country differs")
    if open_deals(s) and open_deals(x):
        flags.append("both have open deals")
    return {"plan_id": plan_id("account", *sorted((a, b))), "object": "account", "id_a": min(a, b), "id_b": max(a, b), "score": score,
            "survivor": s, "absorbed": x, "survivor_reason": reason, "field_winners": winners, "lost_values": lost,
            "moves": {"contacts": cons, "deals": deals, "enrolments": enr}, "flags": flags}


def make_contact_plan(state, a, b, score):
    ra, rb = state.contacts[a], state.contacts[b]

    def enrolments(i):
        return sum(1 for e in state.enrol.values() if e["contact_id"] == i and e["status"] == "active")

    keys = [("has the active enrolment", enrolments(a), enrolments(b)),
            ("most recent activity", ra["last_activity_date"], rb["last_activity_date"]),
            ("most complete", _filled(ra, CONTACT_FIELDS), _filled(rb, CONTACT_FIELDS))]
    s, reason = _pick_survivor(keys, a, b)
    x = b if s == a else a
    rs, rx = state.contacts[s], state.contacts[x]
    winners, lost = {}, []
    for f in CONTACT_FIELDS:
        vs, vx = rs[f].strip(), rx[f].strip()
        winners[f] = {"value": vs if vs else vx, "from": s if vs else x}
        if vx and vs and tn.key(vx) != tn.key(vs):
            lost.append({"field": f, "lost_value": rx[f]})
    winners["do_not_contact"] = {"value": "true" if "true" in (rs["do_not_contact"], rx["do_not_contact"]) else "false", "from": "either"}
    winners["is_decision_maker"] = {"value": "true" if "true" in (rs["is_decision_maker"], rx["is_decision_maker"]) else "false", "from": "either"}
    winners["created_date"] = {"value": min(rs["created_date"], rx["created_date"]), "from": "earliest"}
    winners["last_activity_date"] = {"value": max(rs["last_activity_date"], rx["last_activity_date"]), "from": "latest"}
    enr = sorted(e for e, r in state.enrol.items() if r["contact_id"] == x)
    flags = ["do-not-contact survives"] if "true" in (rs["do_not_contact"], rx["do_not_contact"]) else []
    if rs["account_id"] != rx["account_id"]:
        flags.append("different accounts")
    return {"plan_id": plan_id("contact", *sorted((a, b))), "object": "contact", "id_a": min(a, b), "id_b": max(a, b), "score": score,
            "survivor": s, "absorbed": x, "survivor_reason": reason, "field_winners": winners, "lost_values": lost,
            "moves": {"contacts": [], "deals": [], "enrolments": enr}, "flags": flags}


def make_plan(state, obj, a, b, score):
    return (make_account_plan if obj == "account" else make_contact_plan)(state, a, b, score)


def snapshot(state, plan):
    """Rows that a merge can touch, copied so a failed check can restore them."""
    s, x = plan["survivor"], plan["absorbed"]
    obj = plan["object"]
    snap = {"obj": obj, "tab": {}}
    tab = state.table(obj)
    snap["tab"][s], snap["tab"][x] = dict(tab[s]), dict(tab[x])
    snap["cons"] = {c: dict(state.contacts[c]) for c in plan["moves"]["contacts"]}
    snap["deals"] = {d: dict(state.deals[d]) for d in plan["moves"]["deals"]}
    snap["enrol"] = {e: dict(state.enrol[e]) for e in plan["moves"]["enrolments"]}
    return snap


def restore(state, snap, plan):
    obj = snap["obj"]
    tab = state.table(obj)
    for k, v in snap["tab"].items():
        tab[k] = dict(v)
    for c, v in snap["cons"].items():
        state.contacts[c] = dict(v)
    for d, v in snap["deals"].items():
        state.deals[d] = dict(v)
    for e, v in snap["enrol"].items():
        state.enrol[e] = dict(v)
    state.merged.pop(plan["absorbed"], None)


def apply_plan(state, plan):
    s, x, obj = plan["survivor"], plan["absorbed"], plan["object"]
    tab = state.table(obj)
    for f, w in plan["field_winners"].items():
        tab[s][f] = w["value"]
    if obj == "account":
        for c in plan["moves"]["contacts"]:
            state.contacts[c]["account_id"] = s
        for d in plan["moves"]["deals"]:
            state.deals[d]["account_id"] = s
    else:
        have = {(e["sequence"]) for e in state.enrol.values() if e["contact_id"] == s and e["status"] == "active"}
        for e in plan["moves"]["enrolments"]:
            row = state.enrol[e]
            row["contact_id"] = s
            if row["status"] == "active" and row["sequence"] in have:
                row["status"] = "finished"      # the survivor is already in this sequence
            elif row["status"] == "active":
                have.add(row["sequence"])
    del tab[x]
    state.merged[x] = s


def check_merge(state, plan, dnc_before):
    """Problems found after a merge. An empty list means: nothing orphaned and no opt-out lost."""
    s, x, obj = plan["survivor"], plan["absorbed"], plan["object"]
    problems = []
    tab = state.table(obj)
    if x in tab:
        problems.append("absorbed record still exists")
    if s not in tab:
        problems.append("survivor missing")
    elif dnc_before and tab[s]["do_not_contact"] != "true":
        problems.append("do-not-contact flag lost")
    if obj == "account":
        problems += [f"contact {c} points at removed account" for c, r in sorted(state.contacts.items()) if r["account_id"] == x]
        problems += [f"deal {d} points at removed account" for d, r in sorted(state.deals.items()) if r["account_id"] == x]
        for c in plan["moves"]["contacts"]:
            if c not in state.contacts or state.contacts[c]["account_id"] != s:
                problems.append(f"contact {c} did not move")
        for d in plan["moves"]["deals"]:
            if d not in state.deals or state.deals[d]["account_id"] != s:
                problems.append(f"deal {d} did not move")
    else:
        problems += [f"enrolment {e} points at removed contact" for e, r in sorted(state.enrol.items()) if r["contact_id"] == x]
    return problems


def dnc_before(state, plan):
    obj = plan["object"]
    tab = state.table(obj)
    return "true" in (tab[plan["survivor"]]["do_not_contact"], tab[plan["absorbed"]]["do_not_contact"])


def plan_summary(plan):
    return json.dumps({"winners": {k: v["value"] for k, v in plan["field_winners"].items()}}, sort_keys=True)
