"""Derive a points rubric from closed deals, within segment, with a small-sample guard."""
import math

import yaml


def segment_rates(rows):
    """Win rate per segment from rows of (segment, label, won)."""
    n, w = {}, {}
    for seg, _, won in rows:
        n[seg] = n.get(seg, 0) + 1
        w[seg] = w.get(seg, 0) + int(won)
    return {s: w[s] / n[s] for s in n}


def derive_points(rows, rates, rc):
    """Points per label for one attribute.

    rows: list of (segment, label, won). rates: win rate per segment.
    For each label: wins, and expected wins if the deals had just won at their
    segment's base rate. Points = scale * ln((wins + prior) / (expected + prior)).
    Labels with fewer than min_deals_per_value deals get 0 points.
    """
    stats = {}
    for seg, label, won in rows:
        s = stats.setdefault(label, {"n": 0, "wins": 0, "expected": 0.0})
        s["n"] += 1
        s["wins"] += int(won)
        s["expected"] += rates[seg]
    out = {}
    for label, s in sorted(stats.items()):
        note = ""
        if label == "missing":
            pts, note = 0, "missing value: no points"
        elif s["n"] < rc["min_deals_per_value"]:
            pts, note = 0, f"not enough data (n={s['n']} < {rc['min_deals_per_value']})"
        else:
            raw = rc["points_scale"] * math.log((s["wins"] + rc["prior_wins"]) / (s["expected"] + rc["prior_wins"]))
            raw = max(-rc["max_abs_points"], min(rc["max_abs_points"], raw))
            pts = int(round(raw))
            if abs(pts) < rc["min_abs_points"]:
                pts, note = 0, "effect too small to count"
        out[label] = {"points": pts, "n": s["n"], "wins": s["wins"],
                      "expected_wins": round(s["expected"], 2), "note": note}
    return out


def score_from_points(labels, rubric_attrs):
    """Sum points for an account's labels. Unknown labels score 0."""
    total = 0
    for attr, label in labels.items():
        total += rubric_attrs.get(attr, {}).get(label, {}).get("points", 0)
    return total


def tier_cutoffs(scores, a_share, c_share):
    """A if score >= a_min; C if score <= c_max. Cut-offs come from score quantiles.

    Ties mean the real shares can be larger than asked; the report shows the real shares.
    """
    s = sorted(scores)
    n = len(s)
    a_min = s[min(n - 1, math.ceil((1 - a_share) * n))]
    c_max = s[max(0, math.ceil(c_share * n) - 1)]
    if c_max >= a_min:      # degenerate: no spread
        c_max = a_min - 1
    return {"A_min": a_min, "C_max": c_max}


def build_rubric(deals, accounts, labels_by_account, size_cuts, cfg):
    """Derive the whole rubric dict from training deals."""
    rc = cfg["rubric"]
    seg_rows = [(d["segment_id"], None, d["outcome"] == "won") for d in deals]
    rates = segment_rates(seg_rows)
    attrs = {}
    for attr in rc["attributes"]:
        rows = [(d["segment_id"], labels_by_account[d["account_id"]][attr], d["outcome"] == "won")
                for d in deals]
        attrs[attr] = derive_points(rows, rates, rc)
    scores = [score_from_points(labels_by_account[d["account_id"]], attrs) for d in deals]
    return {
        "status": "DRAFT - not yet reviewed by a person",
        "reviewed_by": None,
        "derived_from": {
            "deals": len(deals), "wins": sum(d["outcome"] == "won" for d in deals),
            "last_close_date": max(d["close_date"] for d in deals),
        },
        "segment_base_rates": {k: round(v, 4) for k, v in sorted(rates.items())},
        "size_in_segment_cuts": size_cuts,
        "attributes": attrs,
        "tiers": tier_cutoffs(scores, rc["tier_a_top_share"], rc["tier_c_bottom_share"]),
    }


def save_rubric(rubric, path):
    """Write the rubric as readable YAML."""
    with open(path, "w") as f:
        f.write("# Derived rubric. A person reviews and may edit points. The scorer reads this file.\n")
        yaml.safe_dump(rubric, f, sort_keys=False, default_flow_style=False)


def load_rubric(path):
    """Read a rubric YAML file."""
    with open(path) as f:
        return yaml.safe_load(f)
