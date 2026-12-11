"""Facts about each order and the distributions that the reports quote. Reads the store only."""
import json

from .config import dt, hours


def pct(vals, q):
    """Nearest-rank percentile of a list of numbers."""
    if not vals:
        return None
    v = sorted(vals)
    k = max(0, min(len(v) - 1, int(-(-q * len(v) // 100)) - 1))
    return v[k]


def order_facts(store):
    exc = {}
    for e in store.q("SELECT order_id, code FROM exceptions ORDER BY id"):
        exc.setdefault(e["order_id"], []).append(e["code"])
    shipped_at = {}
    for t in store.q("SELECT order_id, at FROM transitions WHERE to_state='shipped'"):
        shipped_at[t["order_id"]] = t["at"]
    first_pay = {}
    out = []
    for o in store.q("SELECT * FROM orders ORDER BY order_id"):
        pays = json.loads(o["payments"])
        codes = exc.get(o["order_id"], [])
        if codes:
            path = "needed_a_person"
        elif o["state"] == "cancelled":
            path = "cancelled_by_buyer"
        elif not pays:
            path = "not_paid"
        elif o["autofixed"]:
            path = "auto_fixed"
        else:
            path = "straight_through"
        out.append({"order_id": o["order_id"], "account_id": o["account_id"] or "", "state": o["state"], "path": path, "created_at": o["created_at"],
                    "paid_at": pays[0]["at"] if pays else "", "first_submitted_at": o["first_submitted_at"] or "", "shipped_at": shipped_at.get(o["order_id"], ""), "exceptions": ";".join(codes),
                    "auto_fixed": int(o["autofixed"])})
    return out


def distribution(rows, start_key, end_key, only=None):
    vals = [hours(dt(r[start_key]), dt(r[end_key])) for r in rows if r[start_key] and r[end_key] and (only is None or only(r))]
    return {"n": len(vals), "median": pct(vals, 50), "p90": pct(vals, 90), "max": max(vals) if vals else None, "values": vals}


def exception_waits(store, as_of):
    out = {}
    for e in store.q("SELECT * FROM exceptions ORDER BY id"):
        end = dt(e["resolved_at"]) if e["resolved_at"] else as_of
        d = out.setdefault(e["code"], {"owner": e["owner"], "n": 0, "resolved": 0, "open": 0, "waits": [], "open_waits": []})
        d["n"] += 1
        w = hours(dt(e["opened_at"]), end)
        if e["status"] == "resolved":
            d["resolved"] += 1
            d["waits"].append(w)
        else:
            d["open"] += 1
            d["open_waits"].append(w)
    return out
