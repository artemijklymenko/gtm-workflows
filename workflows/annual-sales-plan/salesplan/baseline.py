"""Baseline year: bookings, win rates on matured deals, productivity per slot, seasonality."""
import datetime as dt
import random
import statistics

from .config import PlanError

SEG_ORDER = ["LOG_MM", "LOG_ENT", "FS_SMB", "FS_MM", "RET_MM", "HC_MM"]


def shrink(wins, n, prior, k):
    return (wins + k * prior) / (n + k)


def booked(data, cfg):
    """Won deals closed inside the window, legacy customer deals excluded."""
    lo, hi = cfg["window_start"], cfg["as_of"]
    return [d for d in data["deals"] if d["outcome"] == "won" and d["cohort"] != "legacy_customer"
            and d["closed"] is not None and lo <= d["closed"] <= hi]


def slots(data):
    """FTE slots per segment: an AE covering n segments counts 1/n in each."""
    out = {s: 0.0 for s in data["segments"]}
    for ae in data["aes"].values():
        for s in ae["segments"]:
            out[s] += 1.0 / len(ae["segments"])
    return out


def build(data, cfg):
    b = cfg["baseline"]
    nb_src = set(b["new_business_sources"])
    cutoff = cfg["as_of"] - dt.timedelta(days=b["maturity_days"])
    segs = [s for s in SEG_ORDER if s in data["segments"]] + [s for s in data["segments"] if s not in SEG_ORDER]
    won = booked(data, cfg)
    total = sum(d["amount"] for d in won)
    slot = slots(data)
    # matured, closed, in-window deals for rates
    mat = [d for d in data["deals"] if d["cohort"] == "in_window" and d["created"] <= cutoff]
    mat_closed = [d for d in mat if d["outcome"] in ("won", "lost")]
    mat_open = [d for d in mat if d["outcome"] == "open"]
    nb_closed = [d for d in mat_closed if d["source"] in nb_src]
    ex_closed = [d for d in mat_closed if d["source"] == b["expansion_source"]]
    nb_w = sum(1 for d in nb_closed if d["outcome"] == "won")
    if not nb_closed:
        raise PlanError("No closed new-business deal created before %s remains, so no win rate can be measured. "
                        "Check the source, outcome and created date columns of deals.csv." % cutoff.isoformat())
    co_rate = nb_w / len(nb_closed)
    ex_w = sum(1 for d in ex_closed if d["outcome"] == "won")
    ex_rate = ex_w / len(ex_closed) if ex_closed else 0.0
    nb_won_all = [d for d in won if d["source"] in nb_src]
    co_prod = total / sum(slot.values()) if sum(slot.values()) else 0.0
    rows = {}
    for s in segs:
        sw = [d for d in won if d["segment"] == s]
        nbw = [d for d in sw if d["source"] in nb_src]
        exw = [d for d in sw if d["source"] == b["expansion_source"]]
        cl = [d for d in nb_closed if d["segment"] == s]
        w = sum(1 for d in cl if d["outcome"] == "won")
        cyc = [(d["closed"] - d["created"]).days for d in nbw if d["cohort"] == "in_window"]
        n_won = len(sw)
        raw_prod = sum(d["amount"] for d in sw) / slot[s] if slot[s] else 0.0
        wt = n_won / (n_won + b["thin_segment_blend"]) if n_won < b["thin_segment_won_deals"] else 1.0
        blended = wt * raw_prod + (1 - wt) * co_prod
        prod = min(raw_prod, blended) if n_won < b["thin_segment_won_deals"] else raw_prod
        ecl = [d for d in ex_closed if d["segment"] == s]
        ew = sum(1 for d in ecl if d["outcome"] == "won")
        rows[s] = {
            "segment": s, "name": data["segment_names"][s], "slots": slot[s],
            "bookings": sum(d["amount"] for d in sw), "won_deals": n_won,
            "new_business_bookings": sum(d["amount"] for d in nbw), "new_business_won": len(nbw),
            "expansion_bookings": sum(d["amount"] for d in exw), "expansion_won": len(exw),
            "closed_matured": len(cl), "won_matured": w,
            "win_rate_raw": (w / len(cl)) if cl else 0.0,
            "win_rate": shrink(w, len(cl), co_rate, b["shrinkage_k"]),
            "expansion_rate": shrink(ew, len(ecl), ex_rate, b["shrinkage_k"]),
            "avg_deal": (sum(d["amount"] for d in nbw) / len(nbw)) if nbw else 0.0,
            "median_cycle_days": statistics.median(cyc) if cyc else 0,
            "productivity_raw": raw_prod, "productivity": prod, "productivity_blend_weight": wt,
            "thin": n_won < b["thin_segment_won_deals"],
            "nb_share": (sum(d["amount"] for d in nbw) / sum(d["amount"] for d in sw)) if sw else 0.0,
        }
    # per AE
    reps = []
    for ae in data["aes"].values():
        mine = [d for d in won if d["owner"] == ae["rep_id"]]
        cl = [d for d in nb_closed if d["owner"] == ae["rep_id"]]
        w = sum(1 for d in cl if d["outcome"] == "won")
        # blend toward the mix-weighted segment rate for this rep's deals
        exp = [rows[d["segment"]]["win_rate"] for d in cl]
        prior = (sum(exp) / len(exp)) if exp else co_rate
        bk = sum(d["amount"] for d in mine)
        reps.append({"rep_id": ae["rep_id"], "name": ae["name"], "segments": ";".join(ae["segments"]),
                     "bookings": bk, "quota": ae["quota"] or 0.0,
                     "attainment": (bk / ae["quota"]) if ae["quota"] else 0.0,
                     "closed_matured": len(cl), "won_matured": w,
                     "win_rate_shrunk": shrink(w, len(cl), prior, b["shrinkage_k"]),
                     "expected_rate": prior, "thin": len(cl) < b["thin_rep_cell_deals"]})
    reps.sort(key=lambda r: r["rep_id"])
    return {
        "segments": rows, "seg_order": segs, "reps": reps, "total_bookings": total, "deal_count": len(won),
        "new_business_bookings": sum(d["amount"] for d in nb_won_all),
        "expansion_bookings": sum(d["amount"] for d in won if d["source"] == b["expansion_source"]),
        "pre_window_bookings": sum(d["amount"] for d in won if d["cohort"] == "pre_window"),
        "company_win_rate": co_rate, "expansion_rate": ex_rate, "cutoff": cutoff,
        "matured_closed": len(nb_closed), "matured_open_excluded": len(mat_open),
        "company_productivity": co_prod, "slots": slot,
        "avg_deal": (sum(d["amount"] for d in nb_won_all) / len(nb_won_all)) if nb_won_all else 0.0,
        "median_cycle_days": statistics.median([(d["closed"] - d["created"]).days for d in nb_won_all
                                                if d["cohort"] == "in_window"] or [0]),
    }


def seasonality(data, cfg, base_total=None):
    """Quarter shares of bookings by calendar quarter of close date, shrunk toward flat."""
    won = booked(data, cfg)
    cap = cfg["capacity"]
    tot = sum(d["amount"] for d in won)

    def shares(ds):
        t = sum(d["amount"] for d in ds)
        q = [0.0] * 4
        for d in ds:
            q[(d["closed"].month - 1) // 3] += d["amount"]
        return [x / t if t else 0.25 for x in q]

    raw = shares(won)
    sh = cap["seasonality_shrink"]
    idx = [(1 - sh) * (r * 4) + sh * 1.0 for r in raw]
    flat = [1.0] * 4
    rng = random.Random(cfg["seed"])
    boots = []
    for _ in range(cap["seasonality_bootstrap"]):
        samp = [won[rng.randrange(len(won))] for _ in range(len(won))]
        boots.append(shares(samp))
    lo = [sorted(b[q] for b in boots)[int(0.05 * len(boots))] for q in range(4)] if boots else raw
    hi = [sorted(b[q] for b in boots)[int(0.95 * len(boots)) - 1] for q in range(4)] if boots else raw
    return {"raw_share": raw, "index": idx if cap["seasonality"] else flat, "index_on": idx,
            "ci_low": lo, "ci_high": hi, "deals": len(won), "total": tot}
