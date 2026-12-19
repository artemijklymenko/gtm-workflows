"""Run the whole analysis once and return every table the reports and charts need."""
from . import atrisk, backtest, health, loader, priority


def month_start(date_str):
    """'YYYY-MM-DD' -> 'YYYY-MM-01'."""
    return date_str[:7] + "-01"


def scoring_revenue(customers):
    """Revenue used for "large account": current ARR, so a downgraded customer is no longer a large account.

    A churned customer has no current ARR, so its booked ARR is used for the months it was a customer.
    The at-risk list and both priority lenses also use current ARR, so one definition holds everywhere.
    """
    return {cid: c["arr_current_eur"] or c["arr_booked_eur"] for cid, c in customers.items()}


def build(data_dir=None, cfg=None):
    """Load, score, backtest, rank. Returns a dict of results."""
    cfg = cfg or loader.load_config()
    customers = loader.load_customers(data_dir)
    accounts = loader.load_accounts(data_dir)
    inputs = loader.load_health_inputs(data_dir)
    solutions = loader.load_solutions(data_dir)
    requests = loader.load_requests(data_dir)
    revenue_hist = scoring_revenue(customers)
    starts = {cid: month_start(c["contract_start_date"]) for cid, c in customers.items()}
    scores = health.score_all(inputs, revenue_hist, cfg["health"], starts)
    as_of = cfg["as_of_month"]
    as_of_arrs = [revenue_hist[cid] for cid in inputs if any(r["month"] == cfg["as_of_month"] for r in inputs[cid])]
    large_threshold = health.large_account_threshold(as_of_arrs, cfg["health"]["silent_decline"]["top_share"])
    now = atrisk.current_results(scores, customers, as_of)
    bt = backtest.run_backtest(scores, customers, cfg, cfg["as_of_date"])
    roll = priority.add_mix(priority.rollup(requests, customers, now, solutions, cfg["priority"]), cfg["priority"])
    roll = priority.recommend(roll, cfg["priority"])
    sens = priority.sensitivity(requests, customers, now, solutions, cfg["priority"], cfg["priority"]["recommend"]["sensitivity_budgets"])
    eligible, excluded = priority.eligible_requests(requests, customers, cfg["priority"])
    return {"cfg": cfg, "customers": customers, "accounts": accounts, "inputs": inputs, "solutions": solutions,
            "requests": requests, "scores": scores, "now": now, "backtest": bt, "rollup": roll,
            "large_threshold": large_threshold, "sensitivity": sens, "eligible": eligible, "excluded": excluded,
            "stale_requests": priority.stale_requests(eligible, customers, now),
            "at_risk": atrisk.at_risk_list(scores, customers, accounts, as_of, cfg["as_of_date"]),
            "watch": atrisk.watch_list(scores, customers, accounts, as_of, cfg["as_of_date"]),
            "too_new": atrisk.too_new_list(scores, customers, accounts, as_of),
            "stale": atrisk.stale_customers(scores, customers, as_of),
            "months": sorted({m for v in scores.values() for m in v})}
