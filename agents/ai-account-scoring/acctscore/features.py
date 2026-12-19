"""Turn an account record into the labels the rubric scores."""
import bisect


def band_label(value, edges):
    """Label a number by which band it falls in. Edges [20, 50] gives <20, 20-49, 50+."""
    if value is None:
        return "missing"
    i = bisect.bisect_right(edges, value)
    if i == 0:
        return f"<{edges[0]}"
    if i == len(edges):
        return f"{edges[-1]}+"
    return f"{edges[i-1]}-{edges[i]-1}"


def share_label(value, edges):
    """Label a 0-1 share by band, e.g. <0.3, 0.3-0.6, 0.8+."""
    if value is None:
        return "missing"
    i = bisect.bisect_right(edges, value)
    if i == 0:
        return f"<{edges[0]}"
    if i == len(edges):
        return f"{edges[-1]}+"
    return f"{edges[i-1]}-{edges[i]}"


def segment_size_cuts(accounts, n_cuts):
    """Per segment, employee cut points that split its accounts into equal groups.

    Uses account headcount only, never deal outcomes, so it cannot leak results.
    """
    by_seg = {}
    for a in accounts.values():
        if a["employees"] is not None:
            by_seg.setdefault(a["segment_id"], []).append(a["employees"])
    cuts = {}
    for seg, vals in by_seg.items():
        vals.sort()
        cuts[seg] = [vals[len(vals) * k // n_cuts] for k in range(1, n_cuts)]
    return cuts


def size_label(employees, segment, cuts):
    """low / mid / high: where the company sits within its own segment."""
    if employees is None or segment not in cuts:
        return "missing"
    names = ["low", "mid", "high"]
    i = bisect.bisect_right(cuts[segment], employees)
    return names[min(i, len(names) - 1)]


def account_labels(acct, cfg, size_cuts):
    """Return {attribute: label} for one account. Blank or missing values give 'missing'."""
    b = cfg["rubric"]["bands"]
    fw, emp = acct.get("field_workers"), acct.get("employees")
    share = round(fw / emp, 4) if fw is not None and emp else None
    tooling = acct.get("current_tooling") or "missing"
    hiring = acct.get("hiring_field_staff") or "missing"
    return {
        "field_workers": band_label(fw, b["field_workers"]),
        "number_of_sites": band_label(acct.get("number_of_sites"), b["number_of_sites"]),
        "field_worker_share": share_label(share, b["field_worker_share"]),
        "current_tooling": tooling,
        "hiring_field_staff": hiring,
        "size_in_segment": size_label(emp, acct.get("segment_id"), size_cuts),
    }
