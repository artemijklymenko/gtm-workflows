"""Request-level priority and the per-solution roll-up.

Two lenses, kept apart:
  retention = ARR x risk weight x (value to customer / 5) / effort
  expansion = ARR x healthy weight x sqrt(value to customer x value to the company) / 5 / effort
Health is never one multiplier on a single score: the retention lens rises with risk, the expansion lens falls.
"""
import math
from collections import Counter, defaultdict

STAGES = ["Open", "Qualified", "Committed", "Built", "Sold", "Declined"]


NO_HEALTH = {"band": "too_new", "silent_decline": False}
"""Stand-in for a customer under contract with no health result for the as-of month (stale or missing inputs).
It takes the too-new weights: no evidence of risk, so no retention weight, and not called healthy, so half the expansion weight."""


def health_or_stand_in(health_now, customer_id):
    """The customer's current health result, or NO_HEALTH when there is none."""
    return health_now.get(customer_id, NO_HEALTH)


def stale_requests(eligible, customers, health_now):
    """Ranked requests whose customer is under contract but has no health result for the as-of month."""
    return [r for r in eligible if r["customer_id"] not in health_now and customers[r["customer_id"]]["status"] != "churned"]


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


def have_it_pairs(requests, customers, cfg):
    """(customer, solution) pairs where the customer's own request is already Built or Sold. Churned customers are ignored."""
    return {(r["customer_id"], r["solution_id"]) for r in requests
            if r["stage"] in cfg["have_it_stages"] and customers[r["customer_id"]]["status"] != "churned"}


def eligible_requests(requests, customers, cfg):
    """Requests that still count as demand. Returns (eligible, excluded_counts).

    Every request is counted once, in this order, under the first reason that applies:
      1. stage is not live (Declined, Sold): "stage Declined", "stage Sold", whoever the customer is;
      2. the customer churned: "churned customer";
      3. the customer already has the solution (its own request is Built or Sold): "already has it".
    So the excluded counts plus the eligible requests add up to all requests, and the stage counts match
    the stage chart.
    """
    live = set(cfg["live_stages"])
    have = have_it_pairs(requests, customers, cfg)
    out, excluded = [], Counter()
    for r in requests:
        c = customers[r["customer_id"]]
        if r["stage"] not in live:
            excluded["stage " + r["stage"]] += 1
        elif c["status"] == "churned":
            excluded["churned customer"] += 1
        elif (r["customer_id"], r["solution_id"]) in have:
            excluded["already has it"] += 1
        else:
            out.append(r)
    return out, excluded


def release_status(requests_for_solution, cfg):
    """'released', 'verify' or 'not built' for one solution, from the stages of all its requests.

    Only requests at stage Built count. Sold (a signed order) never counts: an order does not mean it shipped.
    At least min_built_requests Built requests: released. Exactly one: verify release status. None: not built.
    """
    built = sum(1 for r in requests_for_solution if r["stage"] == "Built")
    if built >= cfg["min_built_requests"]:
        return "released"
    return "verify" if built >= 1 else "not built"


def dedupe_customer_solution(reqs):
    """Keep one request per customer: highest value to customer, then value to the company, then latest date."""
    best = {}
    for r in reqs:
        key = r["customer_id"]
        rank = (r["value_to_customer"], r["value_to_us"], r["requested_date"])
        if key not in best or rank > best[key][0]:
            best[key] = (rank, r)
    return [v[1] for v in best.values()]


def lost_demand(requests_for_solution, customers, health_now):
    """Requests and booked revenue from customers that already left (churned), for one solution.

    This is win-back and "lost while waiting for this" evidence. It is shown beside the ranking and is not
    part of the scores. Booked ARR (what they paid before leaving) is counted once per customer.
    lost_or_at_risk_share is the share of all requests for the solution that came from customers that churned
    or downgraded, or that are red or flagged now.
    """
    churned = [r for r in requests_for_solution if customers[r["customer_id"]]["status"] == "churned"]
    ids = {r["customer_id"] for r in churned}
    n = len(requests_for_solution)

    def lost_or_risky(r):
        c = customers[r["customer_id"]]
        h = health_now.get(r["customer_id"])
        return (c["status"] in ("churned", "downgraded")
                or (h is not None and (h["band"] == "red" or h["silent_decline"])))
    return {"churned_requests": len(churned),
            "churned_open_requests": sum(1 for r in churned if r["stage"] in ("Open", "Qualified", "Committed")),
            "churned_customers": len(ids),
            "churned_booked_eur": sum(customers[c]["arr_booked_eur"] for c in ids),
            "all_requests": n,
            "lost_or_at_risk_share": sum(1 for r in requests_for_solution if lost_or_risky(r)) / n if n else 0.0}


def rollup(requests, customers, health_now, solutions, cfg):
    """One row per solution with revenue counted once per customer per solution."""
    eligible, _ = eligible_requests(requests, customers, cfg)
    have = have_it_pairs(requests, customers, cfg)
    by_sol_all = defaultdict(list)
    for r in requests:
        by_sol_all[r["solution_id"]].append(r)
    by_sol = defaultdict(list)
    for r in eligible:
        by_sol[r["solution_id"]].append(r)
    rows = []
    for sid, sol in solutions.items():
        lost = lost_demand(by_sol_all.get(sid, []), customers, health_now)
        reqs = by_sol.get(sid, [])
        uniq = dedupe_customer_solution(reqs)
        have_ids = {cid for (cid, s2) in have if s2 == sid}
        retention = expansion = arr_total = arr_risk = value_w = 0.0
        for r in uniq:
            c = customers[r["customer_id"]]
            h = health_or_stand_in(health_now, r["customer_id"])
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
            "release": release_status(by_sol_all.get(sid, []), cfg),
            "built": release_status(by_sol_all.get(sid, []), cfg) == "released",
            "verify": release_status(by_sol_all.get(sid, []), cfg) == "verify",
            "built_requests": sum(1 for r in by_sol_all.get(sid, []) if r["stage"] == "Built"),
            **lost,
            "has_committed": any(r["stage"] == "Committed" for r in reqs),
            "largest_customer_arr_eur": max((customers[r["customer_id"]]["arr_current_eur"] for r in uniq), default=0.0),
            "have_it_customers": len(have_ids),
            "have_it_revenue_eur": sum(customers[c]["arr_current_eur"] for c in have_ids),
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


def decline_guards(row, rec):
    """Reasons a solution under the decline line must not be declined automatically (empty list: safe to decline).

    1. A request is already Committed: a build decision was taken.
    2. A requesting customer is above the revenue threshold: the account owner should hear the answer first.
    3. The mix is within a small margin of the decline line: too close to call.
    """
    why = []
    if row.get("has_committed"):
        why.append("a request for it is already Committed, so a build decision was taken")
    if row.get("largest_customer_arr_eur", 0.0) >= rec["decline_large_customer_arr_eur"]:
        why.append(f"a requesting customer holds {_eur(row['largest_customer_arr_eur'])}, above the {_eur(rec['decline_large_customer_arr_eur'])} threshold")
    if row["mix"] >= rec["decline_below_mix"] - rec["decline_margin"]:
        why.append(f"its mix of {row['mix']:.2f} is within {rec['decline_margin']:.2f} of the decline line at {rec['decline_below_mix']:.2f}")
    return why


def recommend(rows, cfg):
    """Add action and one-line reason to every solution row.

    Build now needs three things: the mix clears the priority hurdle, the value score clears the value hurdle,
    and the solution fits in the effort budget. Solutions that clear both hurdles are taken in order of mix and
    their effort points are added up. The first one that would go over the budget, and every one after it,
    is "Next". The value hurdle is a deliberate second gate: a cheap but low-value request can score well on
    mix because effort divides the score, and the gate stops that on purpose.
    """
    rec = dict(cfg["recommend"], min_built_requests=cfg["min_built_requests"])
    unbuilt = sorted((r for r in rows if not r["built"] and not r.get("verify")), key=lambda r: -r["mix"])
    clearing = [r for r in unbuilt if r["mix"] >= rec["priority_hurdle_mix"] and r["value_score"] >= rec["min_value_score"]]
    build, nxt, used = set(), set(), 0
    for r in clearing:
        if not nxt and used + r["effort"] <= rec["effort_budget"]:
            build.add(r["solution_id"])
            used += r["effort"]
        else:
            nxt.add(r["solution_id"])
    budget_text = f"{used} of {rec['effort_budget']} effort points"
    for r in rows:
        live = r["requests"]
        if r["built"]:
            r["action"] = "Sell what is already built"
            r["reason"] = (f"Released: {r['built_requests']} requests at Built. {r['customers']} customer(s) with {_eur(r['revenue_eur'])} "
                           f"are still waiting; {r['have_it_customers']} already have it.")
        elif r.get("verify"):
            r["action"] = "Verify release status"
            r["reason"] = (f"Only {r['built_requests']} request at Built (the rule needs {rec['min_built_requests']}), so it may not have shipped. "
                           f"Confirm with product before selling it or building it. {r['customers']} customer(s) with {_eur(r['revenue_eur'])} "
                           f"are waiting; {r['have_it_customers']} already have it.")
        elif r["mix"] < rec["decline_below_mix"]:
            why = decline_guards(r, rec)
            thin = (f"Thin demand: {r['customers']} customer(s), {_eur(r['revenue_eur'])} behind it, "
                    f"effort {r['effort']}; scores {r['mix']:.2f} of the best solution.")
            if why:
                r["action"] = "Validate with the account owner"
                r["reason"] = f"{thin} Not declined automatically because " + "; ".join(why) + "."
            else:
                r["action"] = "Decline"
                r["reason"] = thin
        elif r["value_score"] < rec["min_value_score"]:
            r["action"] = "Backlog"
            r["reason"] = (f"Below the value hurdle (score {r['value_score']:.1f} of 5, hurdle {rec['min_value_score']}); "
                           f"{r['customers']} customer(s) ask but the ranking is driven by low effort. Only with spare capacity.")
        elif r["mix"] < rec["priority_hurdle_mix"]:
            r["action"] = "Backlog"
            r["reason"] = f"{live} live request(s); mix {r['mix']:.2f} is below the priority hurdle of {rec['priority_hurdle_mix']:.2f}."
        elif r["solution_id"] in build:
            lens = "retention" if r["retention_norm"] >= r["expansion_norm"] else "expansion"
            r["action"] = "Build now"
            r["reason"] = (f"Clears both hurdles (mix {r['mix']:.2f}, value {r['value_score']:.1f}) and fits the budget ({budget_text} used in total). "
                           f"{_eur(r['revenue_eur'])} behind it, {r['risk_share']:.0%} at risk; strongest on the {lens} lens at effort {r['effort']}.")
        else:
            r["action"] = "Next"
            r["reason"] = (f"Clears both hurdles (mix {r['mix']:.2f}, value {r['value_score']:.1f}) but the effort budget of "
                           f"{rec['effort_budget']} points is used up ({used} used before it; it needs {r['effort']}).")
    order = {"Build now": 0, "Next": 1, "Sell what is already built": 2, "Verify release status": 3, "Backlog": 4,
             "Validate with the account owner": 5, "Decline": 6}
    rows.sort(key=lambda r: (order[r["action"]], -r["mix"]))
    return rows


SENSITIVITY_EXPONENTS = (1.0, 0.5, 0.0)
SENSITIVITY_MIXES = ((0.5, 0.5), (0.7, 0.3), (0.3, 0.7), (1.0, 0.0), (0.0, 1.0))


def sensitivity(requests, customers, health_now, solutions, cfg, budgets):
    """Re-run the ranking with one choice changed at a time and record the build-now and next lists.

    Choices: effort exponent, retention / expansion mix, effort budget. Everything else stays as in cfg.
    Returns (settings, summary). settings is a list of dicts with label, dimension, build, next.
    summary maps each solution id to the number of settings in which it is build now, plus the totals.
    """
    import copy
    settings = []

    def run(label, dim, change):
        c = copy.deepcopy(cfg)
        change(c)
        rows = recommend(add_mix(rollup(requests, customers, health_now, solutions, c), c), c)
        settings.append({"label": label, "dimension": dim,
                         "build": [r["solution_id"] for r in rows if r["action"] == "Build now"],
                         "next": [r["solution_id"] for r in rows if r["action"] == "Next"]})
    for e in SENSITIVITY_EXPONENTS:
        run(f"Effort exponent {e:g}", "exponent", lambda c, e=e: c.update(effort_exponent=e))
    for w in SENSITIVITY_MIXES:
        name = "retention only" if w == (1.0, 0.0) else "expansion only" if w == (0.0, 1.0) else f"{w[0] * 100:.0f} / {w[1] * 100:.0f}"
        run(f"Retention / expansion mix {name}", "mix", lambda c, w=w: c.update(mix_weights={"retention": w[0], "expansion": w[1]}))
    for b in budgets:
        run(f"Effort budget {b}", "budget", lambda c, b=b: c["recommend"].update(effort_budget=b))
    counts = Counter(sid for st in settings for sid in st["build"])
    return settings, {"counts": dict(counts), "n": len(settings)}


def ranked(rows, lens):
    """Rows sorted by one lens ('retention' or 'expansion'), highest first, zeros last."""
    return sorted(rows, key=lambda r: -r[f"{lens}_score"])
