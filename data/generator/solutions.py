"""Customer requests for product solutions."""

from .common import clamp, days, weighted_choice

SOLUTION_COLUMNS = ["solution_id", "name", "description", "effort"]
REQUEST_COLUMNS = [
    "request_id", "customer_id", "solution_id", "solution", "requested_date", "request_text",
    "value_to_customer", "value_to_us", "effort", "stage",
]

TEXTS = [
    "Can you add {name}? Our planners ask for it every week.",
    "We want {name} so we can stop doing this by hand.",
    "Any plan for {name}? Other tools in this space have it.",
    "{name} would save our dispatch team a lot of time.",
    "Please look at {name} for our {vertical} sites.",
]
AT_RISK_TEXTS = [
    "{name} is a blocker for our next renewal.",
    "We have asked for {name} three times already. Is it on the roadmap?",
    "Without {name} our managers want to look at other vendors.",
]
AT_RISK_TYPES = ("loud_at_risk", "quiet_at_risk")
SCORE_MIN, SCORE_MAX = 1, 5       # the 1 to 5 scale used for values


def build_solutions(ctx):
    return [{"solution_id": s["id"], "name": s["name"], "description": s["description"], "effort": s["effort"]}
            for s in ctx.cfg["solution_requests"]["solutions"]]


def build_requests(ctx, customers):
    rng = ctx.rng("solutions")
    cfg = ctx.cfg["solution_requests"]
    solutions = cfg["solutions"]
    arr_sorted = sorted(c["arr_booked"] for c in customers)
    strategic_arr = arr_sorted[int(cfg["strategic_arr_quantile"] * (len(arr_sorted) - 1))]
    weights = {}
    for cust in customers:
        weight = cust["arr_booked"] ** cfg["customer_weight_power"]
        weights[cust["customer_id"]] = weight * (cfg["at_risk_weight"] if cust["risk_type"] in AT_RISK_TYPES else 1.0)
    by_id = {c["customer_id"]: c for c in customers}

    rows = []
    for number in range(cfg["count"]):
        cust = by_id[weighted_choice(rng, weights)]
        at_risk = cust["risk_type"] in AT_RISK_TYPES
        # the first requests give every solution at least one request, the rest follow popularity
        solution = solutions[number] if number < len(solutions) else pick_solution(rng, solutions, at_risk)
        requested = request_date(ctx, rng, cust)
        rows.append({
            "customer_id": cust["customer_id"], "solution_id": solution["id"], "solution": solution["name"],
            "requested_date": requested, "request_text": request_text(rng, solution, cust, at_risk, cfg["at_risk_text_share"]),
            "value_to_customer": score(rng, solution["value_to_customer"], cfg["value_noise"]),
            "value_to_us": score(rng, solution["value_to_us"] + (1 if cust["arr_booked"] >= strategic_arr else 0), 0.3),
            "effort": solution["effort"], "stage": pick_stage(ctx, rng, solution, requested),
        })
    rows.sort(key=lambda r: (r["requested_date"], r["customer_id"], r["solution_id"]))
    for number, row in enumerate(rows, start=1):
        row["request_id"] = f"SR{number:04d}"
    return rows


def pick_solution(rng, solutions, at_risk):
    weights = {s["id"]: s["popularity"] * (s["risk_skew"] if at_risk else 1.0) for s in solutions}
    chosen = weighted_choice(rng, weights)
    return next(s for s in solutions if s["id"] == chosen)


def request_date(ctx, rng, cust):
    first = max(cust["start_date"], ctx.window_start)
    last = ctx.window_end
    if cust["event"] == "churn":
        last = min(last, cust["event_date"])
    if last < first:
        first = last
    return first + days(rng.randint(0, (last - first).days))


def request_text(rng, solution, cust, at_risk, at_risk_text_share):
    templates = AT_RISK_TEXTS if at_risk and rng.random() < at_risk_text_share else TEXTS
    vertical = cust["account"]["industry"].lower()
    return rng.choice(templates).format(name=solution["name"].lower(), vertical=vertical)


def score(rng, mean, noise):
    return int(clamp(round(rng.gauss(mean, noise)), SCORE_MIN, SCORE_MAX))


def pick_stage(ctx, rng, solution, requested):
    cfg = ctx.cfg["solution_requests"]
    age = (ctx.window_end - requested).days
    if age < cfg["recent_days"]:
        return weighted_choice(rng, cfg["recent_stage_weights"])
    return weighted_choice(rng, cfg["stage_profiles"][solution["profile"]])
