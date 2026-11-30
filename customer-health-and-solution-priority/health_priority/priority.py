"""Request-level priority and the per-solution roll-up.

Two lenses, kept apart:
  retention = ARR x risk weight x (value to customer / 5) / effort
  expansion = ARR x healthy weight x sqrt(value to customer x value to us) / 5 / effort
Health is never one multiplier on a single score: the retention lens rises with risk, the expansion lens falls.
"""
import math
from collections import Counter, defaultdict

STAGES = ["Open", "Qualified", "Committed", "Built", "Sold", "Declined"]


def risk_weight(band, silent, cfg):
    """Retention weight from band; silent decline counts at least the configured weight."""
    w = cfg["retention"]["risk_weight"][band]
    return max(w, cfg["retention"]["silent_decline_weight"]) if silent else w


def healthy_weight(band, cfg):
    """Expansion weight from band."""
    return cfg["expansion"]["healthy_weight"][band]


def score_request(req, arr, band, silent, cfg):
    """Retention and expansion scores for one request (before roll-up)."""
    div = req["effort"] ** cfg["effort_exponent"]
    vc, vu = req["value_to_customer"], req["value_to_us"]
    retention = arr * risk_weight(band, silent, cfg) * (vc / 5) / div
    expansion = arr * healthy_weight(band, cfg) * math.sqrt(vc * vu) / 5 / div
    return {"retention": retention, "expansion": expansion}


def eligible_requests(requests, customers, health_now, cfg):
    """Live requests from customers that have not churned. Returns (eligible, excluded_counts)."""
    live = set(cfg["live_stages"])
    out, excluded = [], Counter()
    for r in requests:
        c = customers[r["customer_id"]]
        if c["status"] == "churned":
            excluded["churned customer"] += 1
        elif r["stage"] not in live:
            excluded["stage " + r["stage"]] += 1
        else:
            out.append(r)
    return out, excluded


def solution_is_built(requests_for_solution, cfg):
    """A solution counts as built when any request for it is Built or Sold."""
    return any(r["stage"] in cfg["built_stages"] for r in requests_for_solution)


def dedupe_customer_solution(reqs):
    """Keep one request per customer: highest value to customer, then value to us, then latest date."""
    best = {}
    for r in reqs:
        key = r["customer_id"]
        rank = (r["value_to_customer"], r["value_to_us"], r["requested_date"])
        if key not in best or rank > best[key][0]:
            best[key] = (rank, r)
    return [v[1] for v in best.values()]


def rollup(requests, customers, health_now, solutions, cfg):
    """One row per solution with revenue counted once per customer per solution."""
    eligible, _ = eligible_requests(requests, customers, health_now, cfg)
    by_sol_all = defaultdict(list)
    for r in requests:
        by_sol_all[r["solution_id"]].append(r)
    by_sol = defaultdict(list)
    for r in eligible:
        by_sol[r["solution_id"]].append(r)
    rows = []
    for sid, sol in solutions.items():
        reqs = by_sol.get(sid, [])
        uniq = dedupe_customer_solution(reqs)
        retention = expansion = arr_total = arr_risk = value_w = 0.0
        for r in uniq:
            c = customers[r["customer_id"]]
            h = health_now[r["customer_id"]]
            arr = c["arr_current_eur"]
            s = score_request(r, arr, h["band"], h["silent_decline"], cfg)
            retention += s["retention"]
            expansion += s["expansion"]
            arr_total += arr
            arr_risk += arr if (h["band"] == "red" or h["silent_decline"]) else 0.0
            value_w += arr * (r["value_to_customer"] + r["value_to_us"]) / 2
        n = len(reqs)
        rows.append({
            "solution_id": sid, "name": sol["name"], "effort": sol["effort"],
            "customers": len(uniq), "requests": n,
            "revenue_eur": arr_total, "revenue_at_risk_eur": arr_risk,
            "risk_share": arr_risk / arr_total if arr_total else 0.0,
            "avg_value_customer": sum(r["value_to_customer"] for r in reqs) / n if n else 0.0,
            "avg_value_us": sum(r["value_to_us"] for r in reqs) / n if n else 0.0,
            "value_score": value_w / arr_total if arr_total else 0.0,
            "retention_score": retention, "expansion_score": expansion,
            "stages": {s: sum(1 for r in by_sol_all.get(sid, []) if r["stage"] == s) for s in STAGES},
            "built": solution_is_built(by_sol_all.get(sid, []), cfg),
        })
    return rows


def add_mix(rows, cfg):
    """Scale both lenses to the best solution = 1 and add the weighted mix."""
    max_r = max((r["retention_score"] for r in rows), default=0) or 1.0
    max_e = max((r["expansion_score"] for r in rows), default=0) or 1.0
    w = cfg["mix_weights"]
    for r in rows:
        r["retention_norm"] = r["retention_score"] / max_r
        r["expansion_norm"] = r["expansion_score"] / max_e
        r["mix"] = w["retention"] * r["retention_norm"] + w["expansion"] * r["expansion_norm"]
    return rows


def _eur(v):
    return f"EUR {v:,.0f}"


def recommend(rows, cfg):
    """Add action and one-line reason. Sorted: built solutions to sell, then build now, backlog, decline."""
    rec = cfg["recommend"]
    unbuilt = sorted((r for r in rows if not r["built"]), key=lambda r: -r["mix"])
    eligible = [r for r in unbuilt if r["mix"] >= rec["decline_below_mix"] and r["value_score"] >= rec["min_value_score"]]
    top = {r["solution_id"] for r in eligible[:rec["build_top_n"]]}
    for r in rows:
        live = r["requests"]
        if r["built"]:
            r["action"] = "Sell what is already built"
            r["reason"] = (f"Already built for {r['stages']['Built'] + r['stages']['Sold']} request(s); "
                           f"{r['customers']} customer(s) with {_eur(r['revenue_eur'])} are still waiting.")
        elif r["mix"] < rec["decline_below_mix"]:
            r["action"] = "Decline"
            r["reason"] = (f"Thin demand: {r['customers']} customer(s), {_eur(r['revenue_eur'])} behind it, "
                           f"effort {r['effort']}; scores {r['mix']:.2f} of the best solution.")
        elif r["value_score"] < rec["min_value_score"]:
            r["action"] = "Backlog"
            r["reason"] = (f"Low value (score {r['value_score']:.1f} of 5, floor {rec['min_value_score']}); "
                           f"{r['customers']} customer(s) ask but the ranking is driven by low effort. Only with spare capacity.")
        elif r["solution_id"] in top:
            lens = "retention" if r["retention_norm"] >= r["expansion_norm"] else "expansion"
            r["action"] = "Build now"
            r["reason"] = (f"{_eur(r['revenue_eur'])} behind it, {r['risk_share']:.0%} at risk; "
                           f"strongest on the {lens} lens at effort {r['effort']}.")
        else:
            r["action"] = "Backlog"
            r["reason"] = f"{live} live request(s), mix {r['mix']:.2f} of the best; not in the top {rec['build_top_n']}."
    order = {"Build now": 0, "Sell what is already built": 1, "Backlog": 2, "Decline": 3}
    rows.sort(key=lambda r: (order[r["action"]], -r["mix"]))
    return rows


def ranked(rows, lens):
    """Rows sorted by one lens ('retention' or 'expansion'), highest first, zeros last."""
    return sorted(rows, key=lambda r: -r[f"{lens}_score"])
