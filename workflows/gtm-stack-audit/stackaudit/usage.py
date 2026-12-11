"""Cost and usage per tool. Seat classes. One definition of "active"."""
from datetime import timedelta
from decimal import Decimal

from .config import dec, eur, months_of_window

CLASSES = ["leaver", "protected", "grace", "unused_never", "unused_lapsed", "quiet", "underused", "active"]


def annual_cost(c):
    """Annual cost today: seats times unit price times 12, or the flat fee."""
    if c["price_model"] == "per_seat_month":
        return eur(c["unit_price"] * c["seats_bought"] * 12)
    return eur(c["unit_price"])


def renewal_unit_price(c):
    return c["unit_price"] * (Decimal(100) + c["uplift_pct"]) / Decimal(100)


def renewal_cost(c, seats=None):
    """Annual cost after the uplift. Seats default to the seats bought."""
    if c["price_model"] == "per_seat_month":
        n = c["seats_bought"] if seats is None else seats
        return eur(renewal_unit_price(c) * n * 12)
    return eur(renewal_unit_price(c))


def active_window(cfg):
    ms = months_of_window(cfg)
    return ms[-cfg["usage"]["active_months"]:]


def classify_seats(data, cfg):
    """One row per seat with its class. Order of tests: leaver, protected type, grace, unused, quiet, under-used, active."""
    win = active_window(cfg)
    months = months_of_window(cfg)
    u = cfg["usage"]
    out = []
    for s in sorted(data.seats, key=lambda x: (x["tool_id"], x["user_id"])):
        usage = data.usage.get((s["tool_id"], s["user_id"]), {})
        in_win = sum(v[1] for m, v in usage.items() if m in win)
        total = sum(v[1] for v in usage.values())
        logins = sum(v[0] for m, v in usage.items() if m in win)
        user = data.users[s["user_id"]]
        left = user["status"] == "left" and user["left_date"] <= cfg["as_of"]
        if left:
            cls = "leaver"
        elif s["seat_type"] in u["protected_seat_types"]:
            cls = "protected"
        elif (cfg["as_of"] - s["assigned"]) <= timedelta(days=u["grace_days"]):
            cls = "grace"
        elif in_win < u["active_min_actions"]:
            recent = sum(v[1] for m, v in usage.items() if m in months[-u["quiet_lookback_months"]:])
            cls = "unused_never" if total == 0 else "quiet" if recent >= u["active_min_actions"] else "unused_lapsed"
        elif in_win < u["underused_below"]:
            cls = "underused"
        else:
            cls = "active"
        out.append({"tool_id": s["tool_id"], "user_id": s["user_id"], "seat_type": s["seat_type"], "assigned": s["assigned"],
                    "user_status": user["status"], "actions_window": in_win, "actions_total": total, "logins_window": logins, "class": cls})
    return out


def monthly_active(data, cfg, tool_id):
    """Standard seats with at least one key action, per month. A seat counts in the months it was used, leavers included for the months before they left."""
    res = []
    for m in months_of_window(cfg):
        n = 0
        for s in data.seats:
            if s["tool_id"] != tool_id or s["seat_type"] != "standard":
                continue
            v = data.usage.get((tool_id, s["user_id"]), {}).get(m)
            if v and v[1] >= cfg["usage"]["active_min_actions"]:
                n += 1
        res.append(n)
    return res


def trend(series, cfg):
    k = cfg["usage"]["trend_months"]
    first, last = sum(series[:k]) / k, sum(series[-k:]) / k
    if first == 0:
        return first, last, None, "new" if last > 0 else "none"
    pct = (last - first) / first * 100
    flat = cfg["usage"]["trend_flat_pct"]
    return first, last, pct, "rising" if pct > flat else "falling" if pct < -flat else "flat"


def tool_costs(data, cfg, seat_rows):
    by_tool = {}
    for r in seat_rows:
        by_tool.setdefault(r["tool_id"], []).append(r)
    rows = []
    for tid in sorted(data.tools):
        t = data.tools[tid]
        c = data.contracts.get(tid)
        seats = by_tool.get(tid, [])
        cnt = {k: sum(1 for s in seats if s["class"] == k) for k in CLASSES}
        assigned = len(seats)
        active = cnt["active"] + cnt["underused"]
        standard_base = assigned - cnt["protected"] - cnt["grace"]
        ser = monthly_active(data, cfg, tid)
        first, last, pct, label = trend(ser, cfg)
        cost = annual_cost(c) if c else None
        bought = c["seats_bought"] if c else None
        rows.append({
            "tool_id": tid, "name": t["name"], "category": t["category"], "owner_team": t["owner_team"],
            "price_model": c["price_model"] if c else "", "annual_cost": cost,
            "seats_bought": bought, "seats_assigned": assigned,
            "seats_unassigned": (max(0, bought - assigned) if bought else None),
            "seats_active": active, "seats_underused": cnt["underused"], "seats_unused_never": cnt["unused_never"],
            "seats_unused_lapsed": cnt["unused_lapsed"], "seats_quiet": cnt["quiet"], "seats_leaver": cnt["leaver"], "seats_protected": cnt["protected"], "seats_grace": cnt["grace"],
            "active_share": (active / standard_base) if standard_base else 0.0,
            "cost_per_active_user": (eur(cost / active) if (cost is not None and active) else None),
            "trend_first": first, "trend_last": last, "trend_pct": pct, "trend_label": label, "monthly_active": ser,
        })
    return rows
