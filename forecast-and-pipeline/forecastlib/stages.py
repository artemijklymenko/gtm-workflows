"""Time in stage: typical durations learned from history, and stalled-deal detection."""
from collections import defaultdict
from statistics import median


def completed_stays(data, cutoff, open_stages):
    """Stays in an open stage that ended before `cutoff`.

    Each stay: deal_id, stage, days, forward (True if the deal moved to a later stage, False if
    it was lost from there), size_band, source. Stays still running at `cutoff` are not included.
    """
    stays = []
    for deal_id, rows in data.history.items():
        deal = data.deals[deal_id]
        for (t0, _, stage, _), (t1, _, nxt, _) in zip(rows, rows[1:]):
            if t1 >= cutoff or stage not in open_stages:
                continue
            stays.append({"deal_id": deal_id, "stage": stage, "days": (t1 - t0).total_seconds() / 86400,
                          "forward": nxt != "Closed Lost", "size_band": deal["size_band"],
                          "source": deal["source"], "segment": deal["segment"], "owner": deal["owner"]})
    return stays


def typical_table(stays):
    """Median days of forward stays at three levels of detail.

    Keys: (stage, None, None), (stage, size_band, None), (stage, size_band, source). Value: (median, n).
    """
    groups = defaultdict(list)
    for s in stays:
        if s["forward"]:
            groups[(s["stage"], None, None)].append(s["days"])
            groups[(s["stage"], s["size_band"], None)].append(s["days"])
            groups[(s["stage"], s["size_band"], s["source"])].append(s["days"])
    return {k: (median(v), len(v)) for k, v in groups.items()}


def lookup_typical(table, stage, size_band, source, min_stays):
    """Typical days for a stage, using the most detailed cell that has `min_stays` stays.

    Order: stage + size band + source, then stage + size band, then stage alone.
    Returns (days, n, basis), or None if the stage has no stays at all.
    """
    for key, basis in (((stage, size_band, source), "stage+size band+source"),
                       ((stage, size_band, None), "stage+size band")):
        cell = table.get(key)
        if cell and cell[1] >= min_stays:
            return cell[0], cell[1], basis
    whole = table.get((stage, None, None))
    if whole:
        return whole[0], whole[1], "stage"
    return None


def stage_entered(data, deal_id, cutoff):
    """(stage, timestamp it was entered) for the deal as of `cutoff`, or None if not yet created."""
    current = None
    for t, _, to_stage, _ in data.history[deal_id]:
        if t < cutoff:
            current = (to_stage, t)
        else:
            break
    return current


def stalled_deals(data, snapshot_date, cutoff, typicals, cfg):
    """Open deals in the snapshot with days in stage and whether they are stalled.

    Stalled means days in stage > multiplier x typical for that stage (by size band and source if the sample allows).
    Returns a list of dicts sorted with the worst first.
    """
    out = []
    for deal_id, row in data.snapshots[snapshot_date].items():
        entered = stage_entered(data, deal_id, cutoff)
        if entered is None:
            continue
        typical = lookup_typical(typicals, row["stage"], data.deals[deal_id]["size_band"],
                                 data.deals[deal_id]["source"], cfg["stalled"]["min_stays_for_split"])
        if typical is None:
            continue
        days = (cutoff - entered[1]).total_seconds() / 86400
        out.append({"deal_id": deal_id, "stage": row["stage"], "days_in_stage": days,
                    "typical_days": typical[0], "typical_n": typical[1], "typical_basis": typical[2],
                    "ratio": days / typical[0], "stalled": days > cfg["stalled"]["multiplier"] * typical[0]})
    return sorted(out, key=lambda r: -r["ratio"])


def stalled_set(data, snapshot_date, cutoff, typicals, cfg):
    """Ids of stalled deals in the snapshot."""
    return {r["deal_id"] for r in stalled_deals(data, snapshot_date, cutoff, typicals, cfg) if r["stalled"]}


def stage_summary(stays):
    """Per stage: forward stays with median and 75th percentile, and lost stays with median."""
    out = {}
    stages = {s["stage"] for s in stays}
    for stage in stages:
        fwd = sorted(s["days"] for s in stays if s["stage"] == stage and s["forward"])
        lost = sorted(s["days"] for s in stays if s["stage"] == stage and not s["forward"])
        out[stage] = {"forward_n": len(fwd), "forward_median": median(fwd) if fwd else None,
                      "forward_p75": fwd[int(0.75 * (len(fwd) - 1))] if fwd else None,
                      "lost_n": len(lost), "lost_median": median(lost) if lost else None}
    return out
