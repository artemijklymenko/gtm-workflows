"""Target, month by month capacity, gap and hiring plan."""
import math

MONTHS = list(range(1, 13))


def ramp_at(ramp, k):
    """Share of full productivity k months after the start month (k = 0 is the start month)."""
    if k < 0:
        return 0.0
    return ramp[k] if k < len(ramp) else 1.0


def month_weights(index):
    """Share of the year's bookings expected in each month. Sums to 1."""
    return [index[(m - 1) // 3] / 12.0 for m in MONTHS]


def largest_remainder(values, total):
    """Whole-euro integers that sum exactly to total, closest to the proportional values."""
    floors = [math.floor(v) for v in values]
    short = int(total) - sum(floors)
    order = sorted(range(len(values)), key=lambda i: (-(values[i] - floors[i]), i))
    for i in order[:max(short, 0)]:
        floors[i] += 1
    return floors


def targets(cfg, base):
    g = cfg["target"]["growth_rate"]
    total = int(round(base["total_bookings"] * (1 + g)))
    segs = base["seg_order"]
    share = cfg["target"]["segment_share"]
    seg_vals = largest_remainder([total * share.get(s, 0.0) for s in segs], total)
    return {"total": total, "segment": dict(zip(segs, seg_vals)), "growth": g}


def existing_slots(data, cfg):
    """Per AE, per segment, per month of the plan year: effective FTE from the tenure ramp."""
    year = cfg["plan_year"]
    ramp = cfg["capacity"]["ramp"]
    out = {}
    for ae in data["aes"].values():
        n = len(ae["segments"])
        arr = []
        for m in MONTHS:
            k = (year - ae["start_date"].year) * 12 + (m - ae["start_date"].month)
            arr.append(ramp_at(ramp, k))
        out[ae["rep_id"]] = {"segments": {s: 1.0 / n for s in ae["segments"]}, "ramp": arr}
    return out


def win_factor(seg_row, delta):
    if not delta or seg_row["win_rate"] <= 0:
        return 1.0
    return max(0.0, 1.0 + seg_row["nb_share"] * delta / seg_row["win_rate"])


def survival(a, k):
    return (1.0 - a) ** ((k + 0.5) / 12.0)


def hire_months(h_start, ramp, a):
    """Effective FTE of one hire in each plan month (ramp times survival since start)."""
    return [ramp_at(ramp, m - h_start) * survival(a, m - h_start) if m >= h_start else 0.0 for m in MONTHS]


def capacity(base, season, existing, hires, p):
    """p: dict with attrition, ramp, prod_mult, win_delta, slip, seasonal (bool)."""
    idx = season["index_on"] if p["seasonal"] else [1.0] * 4
    w = month_weights(idx)
    out = {}
    for s in base["seg_order"]:
        row = base["segments"][s]
        scale = row["productivity"] * p["prod_mult"] * win_factor(row, p["win_delta"])
        ex = [0.0] * 12
        for e in existing.values():
            cov = e["segments"].get(s, 0.0)
            if cov:
                for i, m in enumerate(MONTHS):
                    ex[i] += cov * e["ramp"][i] * survival(p["attrition"], m - 1)
        hi = [0.0] * 12
        for h in hires:
            if h["segment"] != s:
                continue
            start = h["planned_start"] + p["slip"]
            hm = hire_months(start, p["ramp"], p["attrition"])
            for i in range(12):
                hi[i] += hm[i]
        out[s] = {"existing": [scale * w[i] * ex[i] for i in range(12)],
                  "hires": [scale * w[i] * hi[i] for i in range(12)], "weights": w}
    return out


def params(cfg, **kw):
    c = cfg["capacity"]
    p = {"attrition": c["attrition_annual"], "ramp": list(c["ramp"]), "prod_mult": c["productivity_multiplier"],
         "win_delta": c["win_rate_delta"], "slip": c["hire_slip_months"], "seasonal": c["seasonality"]}
    p.update(kw)
    return p


def annual(cap_seg):
    return sum(cap_seg["existing"]) + sum(cap_seg["hires"])


def hire_contribution(base, season, seg, start, p):
    """Annual bookings capacity of one hire in seg starting in month start (1..12)."""
    hire = {"segment": seg, "planned_start": start}
    cap = capacity(base, season, {}, [hire], dict(p, slip=0))
    return annual(cap[seg])


def plan_hires(cfg, base, season, existing, tgt, p, support=None):
    """Hire count and latest start per segment so that capacity meets the segment target."""
    h = cfg["hiring"]
    earliest = h["earliest_start_month"]
    tol = h["rounding_tolerance"]
    cap0 = capacity(base, season, existing, [], p)
    hires, summary = [], []
    for s in base["seg_order"]:
        gap = tgt["segment"][s] - annual(cap0[s])
        c_early = hire_contribution(base, season, s, earliest, p)
        c_jan = hire_contribution(base, season, s, 1, p)
        n = 0
        gap_hires = 0
        note = ""
        if gap > 0 and c_early < h["min_hire_contribution"]:
            note = "no hire: one hire would add EUR %d in the year, under the floor of EUR %d. The gap stays with existing AEs as stretch." % (c_early, h["min_hire_contribution"])
        elif gap > 0 and c_early > 0:
            n = max(0, math.ceil(gap / c_early - tol))
            n = min(n, h["max_hires_per_segment"])
            gap_hires = n
            if support is not None and n > support[s]:
                note = "territory limit: the gap needs %d hire(s) but the segment's account potential supports %d." % (n, support[s])
                n = support[s]
        latest = None
        last_useful = None
        if n:
            for m in range(earliest, 13):
                if n * hire_contribution(base, season, s, m, p) >= gap - tol * c_early:
                    latest = m
            if latest is None:
                latest = earliest
            for m in range(1, 13):
                if c_jan > 0 and hire_contribution(base, season, s, m, p) / c_jan >= h["useful_contribution_floor"]:
                    last_useful = m
        for _ in range(n):
            hires.append({"segment": s, "planned_start": earliest, "latest_start": latest})
        summary.append({"segment": s, "target": tgt["segment"][s], "capacity_before": annual(cap0[s]), "gap": gap,
                        "hires": n, "gap_hires": gap_hires, "contribution_per_hire": c_early, "latest_start": latest,
                        "last_useful_start": last_useful, "note": note})
    for i, hh in enumerate(hires, start=1):
        hh["hire_id"] = "H%02d" % i
    return hires, summary


def evaluate(base, season, existing, hires, tgt, p):
    cap = capacity(base, season, existing, hires, p)
    rows = []
    for s in base["seg_order"]:
        a = annual(cap[s])
        rows.append({"segment": s, "target": tgt["segment"][s], "capacity": a,
                     "shortfall": max(0.0, tgt["segment"][s] - a)})
    return {"segments": rows, "capacity": sum(r["capacity"] for r in rows),
            "shortfall": sum(r["shortfall"] for r in rows), "detail": cap}


def monthly_table(base, season, tgt, cap, p):
    """Rows per segment per month plus company rows."""
    idx = season["index_on"] if p["seasonal"] else [1.0] * 4
    w = month_weights(idx)
    rows = []
    tot = {m: {"target": 0.0, "existing": 0.0, "hires": 0.0} for m in MONTHS}
    for s in base["seg_order"]:
        for i, m in enumerate(MONTHS):
            t = tgt["segment"][s] * w[i]
            e, h = cap[s]["existing"][i], cap[s]["hires"][i]
            rows.append((s, m, t, e, h))
            tot[m]["target"] += t
            tot[m]["existing"] += e
            tot[m]["hires"] += h
    for m in MONTHS:
        rows.append(("ALL", m, tot[m]["target"], tot[m]["existing"], tot[m]["hires"]))
    return rows
