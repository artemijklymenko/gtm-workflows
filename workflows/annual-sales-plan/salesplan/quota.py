"""Quotas from territory potential, scaled to target plus over-assignment."""
from .capacity import MONTHS, largest_remainder, ramp_at


def productive_share(ramp, start_month):
    """Share of a full year a hire is productive in the plan year, from the ramp curve."""
    return sum(ramp_at(ramp, m - start_month) for m in MONTHS if m >= start_month) / 12.0


def assign_managers(data, hires):
    """Each hire reports to the manager with fewer AEs, then the lower rep id."""
    teams = {}
    for ae in data["aes"].values():
        teams[ae["manager_id"]] = teams.get(ae["manager_id"], 0) + 1
    out = {}
    for h in hires:
        m = sorted(teams, key=lambda k: (teams[k], k))[0]
        out[h["hire_id"]] = m
        teams[m] += 1
    return out


def clamp_scale(weights, last, band, total):
    """Scale weights to total, clamping rows that have a last-year quota to +/- band. Returns (values, status)."""
    fixed = {}
    keys = list(weights)
    for _ in range(len(keys) + 1):
        free = [k for k in keys if k not in fixed]
        rem = total - sum(fixed.values())
        wsum = sum(weights[k] for k in free)
        if not free or wsum <= 0:
            break
        scale = rem / wsum
        hi_v, lo_v = {}, {}
        for k in free:
            v = weights[k] * scale
            ly = last.get(k)
            if ly:
                hi, lo = ly * (1 + band), ly * (1 - band)
                if v > hi:
                    hi_v[k] = (v - hi, hi)
                elif v < lo:
                    lo_v[k] = (lo - v, lo)
        if not hi_v and not lo_v:
            break
        # fix only the side with the larger breach, so one clamp can relieve the other
        side = hi_v if sum(x[0] for x in hi_v.values()) >= sum(x[0] for x in lo_v.values()) else lo_v
        for k, (_, bound) in side.items():
            fixed[k] = bound
    free = [k for k in keys if k not in fixed]
    rem = total - sum(fixed.values())
    wsum = sum(weights[k] for k in free)
    vals, status = {}, "ok"
    if free and wsum > 0 and rem >= 0:
        for k in free:
            vals[k] = weights[k] * rem / wsum
        vals.update(fixed)
    elif not free and abs(rem) < 1e-6:
        vals = dict(fixed)
    else:
        # the band cannot be kept together with the total: the total wins, everyone is scaled
        status = "band_infeasible"
        ws = sum(weights.values())
        vals = {k: weights[k] * total / ws for k in keys}
        fixed = {}
    return vals, fixed, status


def build(data, cfg, terr, hires, tgt, base_ramp):
    q = cfg["quota"]
    total = int(round(tgt["total"] * (1 + q["over_assignment"])))
    mgr = assign_managers(data, hires)
    pf, weights, last = {}, {}, {}
    for k in sorted(data["aes"]):
        pf[k] = 1.0
        last[k] = data["aes"][k]["quota"]
    for h in hires:
        pf[h["hire_id"]] = productive_share(base_ramp, h["planned_start"] + cfg["capacity"]["hire_slip_months"])
    for k in pf:
        weights[k] = terr["after"][k] * pf[k]
    vals, fixed, status = clamp_scale(weights, last, q["band"], total)
    keys = sorted(vals)
    ints = largest_remainder([vals[k] for k in keys], total)
    quota = dict(zip(keys, ints))
    rows = []
    raw_scale = total / sum(weights.values())
    for k in keys:
        raw = weights[k] * raw_scale
        ly = last.get(k)
        note = ""
        if k in terr["slots"] and terr["slots"][k]["hire"]:
            note = "new hire: quota ramped to %d%% of a full year" % round(100 * pf[k])
        elif k in fixed:
            note = "clamped to the %s of +/-%d%% around last year's quota (unclamped EUR %d)" % (
                "ceiling" if vals[k] > ly else "floor", round(100 * q["band"]), round(raw))
        elif status == "band_infeasible" and ly and abs(quota[k] / ly - 1) > q["band"] + 1e-9:
            note = "outside the +/-%d%% band: the band and the total cannot both hold" % round(100 * q["band"])
        rows.append({"rep_id": k, "manager_id": mgr.get(k) or data["aes"][k]["manager_id"], "productive_share": pf[k],
                     "last_year": ly, "raw": raw, "quota": quota[k], "note": note,
                     "change_pct": ((quota[k] / ly - 1) if ly else None)})
    return {"rows": rows, "total": total, "status": status, "managers": mgr, "by_id": quota}
