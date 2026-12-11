"""Seat right-sizing at the next renewal, never today."""
from datetime import timedelta

from .config import eur
from .renewals import effective_date, notice_by
from .usage import renewal_unit_price


def in_year(amount, effective, cfg):
    """Part of an annual amount that lands inside the next 12 months, by days after the effective date."""
    horizon_end = cfg["as_of"] + timedelta(days=cfg["renewal"]["horizon_days"])
    days = (horizon_end - effective).days
    days = max(0, min(cfg["renewal"]["horizon_days"], days))
    return eur(amount * days / cfg["renewal"]["horizon_days"])


def target_seats(c, keep, cfg, extra=0, cap=True):
    """Seats to hold after renewal: seats still needed plus headroom, rounded up, never under the contract floor."""
    need = keep + extra
    h = cfg["seats"]["headroom_pct"]
    with_room = (need * (100 + h) + 99) // 100
    floor = 0
    if c["floor_pct"]:
        floor = (c["seats_bought"] * c["floor_pct"] + 99) // 100
    tgt = max(with_room, floor)
    if cap:
        tgt = min(tgt, c["seats_bought"])
    return tgt, floor


def rightsize(c, counts, cfg, extra=0):
    """counts: seat class counts for this tool. Returns the right-sizing facts for a per-seat contract."""
    assigned = sum(counts.values())
    removable_low = counts["leaver"] + counts["unused_never"] + counts["unused_lapsed"]
    keep_low = assigned - removable_low
    keep_high = keep_low - counts["underused"]
    t_low, floor = target_seats(c, keep_low, cfg, extra, cap=(extra == 0))
    t_high, _ = target_seats(c, keep_high, cfg, extra, cap=(extra == 0))
    unit = renewal_unit_price(c)
    return {"assigned": assigned, "keep_low": keep_low, "keep_high": keep_high, "target_base": t_low, "target_high": t_high, "floor_seats": floor,
            "removed_base": c["seats_bought"] - t_low, "removed_high": c["seats_bought"] - t_high,
            "saving_base": eur(unit * (c["seats_bought"] - t_low) * 12), "saving_high": eur(unit * (c["seats_bought"] - t_high) * 12),
            "floor_binds": bool(c["floor_pct"]) and floor > ((keep_low * (100 + cfg["seats"]["headroom_pct"]) + 99) // 100)}


def seat_counts(seat_rows, tool_id):
    from .usage import CLASSES
    cnt = {k: 0 for k in CLASSES}
    for s in seat_rows:
        if s["tool_id"] == tool_id:
            cnt[s["class"]] += 1
    return cnt


def rightsizing_table(data, cfg, seat_rows):
    rows = []
    for tid in sorted(data.contracts):
        c = data.contracts[tid]
        if c["price_model"] != "per_seat_month":
            continue
        cnt = seat_counts(seat_rows, tid)
        r = rightsize(c, cnt, cfg)
        r.update({"tool_id": tid, "seats_bought": c["seats_bought"], "unassigned": max(0, c["seats_bought"] - r["assigned"]),
                  "over_assigned": max(0, r["assigned"] - c["seats_bought"]), "counts": cnt,
                  "unit_price_after_renewal": eur(renewal_unit_price(c)), "effective": effective_date(c, cfg), "notice_by": notice_by(c, cfg)})
        rows.append(r)
    return rows
