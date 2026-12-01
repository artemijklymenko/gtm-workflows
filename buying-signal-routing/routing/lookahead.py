"""The no-look-ahead check: change everything dated after a cut-off, and see whether any earlier decision moves."""
import copy
from datetime import date, timedelta

from .common import parse_ts
from .pipeline import run_pipeline

COMPARE = ["row", "signal_id", "arrived_at", "final_stage", "reason", "match_status", "match_confidence", "account_id", "score",
           "receiver", "delivery", "alert_id", "duplicate_of_row"]


def _arrival_date(row):
    try:
        return parse_ts(row["arrived_at"]).date()
    except (ValueError, KeyError, TypeError):
        return None


def mutate_future(ctx, raw_rows, cut):
    """Copies of the context and raw rows with everything dated after `cut` changed, not removed."""
    c = copy.deepcopy(ctx)
    rows = [dict(r) for r in raw_rows]
    accounts = sorted(c.accounts)
    later = [a for a in accounts if c.accounts[a]["created"] > cut]
    for i, a in enumerate(later):
        acc = c.accounts[a]
        acc.update(name=f"Zz Future {i}", owner="R11", field_workers=1, tooling="none")
    shifted = {}
    for dom, a in c.domain_to_account.items():
        shifted[dom] = later[(later.index(a) + 1) % len(later)] if a in later else a
    c.domain_to_account = shifted
    for a, deals in c.deals_by_account.items():
        for d in deals:
            if d["created"] > cut:
                d.update(created=cut + timedelta(days=400), close=cut + timedelta(days=500), outcome="open" if d["outcome"] != "open" else "won")
            elif d["outcome"] != "open" and d["close"] is not None and d["close"] > cut:
                d.update(close=d["close"] + timedelta(days=90), outcome="lost" if d["outcome"] == "won" else "won")
    c.churn = {a: (d + timedelta(days=30) if d > cut else d) for a, d in c.churn.items()}
    for a in accounts[::7]:
        if a not in c.churn and a not in c.dnc:
            c.dnc[a] = cut + timedelta(days=1)          # new flags that only exist after the cut-off
    c.dnc = {a: (d + timedelta(days=45) if d > cut else d) for a, d in c.dnc.items()}
    for rep, spans in list(c.rep_status.items()):
        c.rep_status[rep] = [(("left" if s == "leave" else "leave"), f, t) if f > cut else (s, f, t) for s, f, t in spans]
    c.rep_status["R04"] = c.rep_status.get("R04", []) + [("left", cut + timedelta(days=1), None)]
    c.rep_status["R09"] = c.rep_status.get("R09", []) + [("leave", cut + timedelta(days=1), cut + timedelta(days=60))]
    for r in rows:
        d = _arrival_date(r)
        if d is not None and d > cut:
            r["company_name"], r["domain"], r["signal_type"] = "Garbage Future Name", "", "web_visit"
            r["feed"] = "site_analytics"
    return c, rows


def compare(base, mutated, raw_rows, cut):
    """Rows dated on or before the cut-off whose decision differs between the two runs."""
    keep = {i for i, r in enumerate(raw_rows, start=1) if (_arrival_date(r) is not None and _arrival_date(r) <= cut)}
    bad = []
    a = {d["row"]: d for d in base["decisions"]}
    b = {d["row"]: d for d in mutated["decisions"]}
    for n in sorted(keep):
        if any(a[n][k] != b[n][k] for k in COMPARE):
            bad.append(n)
    texts_a = {x["alert_id"]: x["text"] for x in base["alerts"] if x["row"] in keep}
    texts_b = {x["alert_id"]: x["text"] for x in mutated["alerts"] if x["row"] in keep}
    if texts_a != texts_b:
        bad.append(-1)
    return bad, len(keep)


def check(ctx, raw_rows, cfg, cut):
    """Run the pipeline on the real and the mutated future. Returns (differing rows, rows compared)."""
    base = run_pipeline(ctx, raw_rows, cfg, simulate=False)
    c2, rows2 = mutate_future(ctx, raw_rows, cut)
    mut = run_pipeline(c2, rows2, cfg, simulate=False)
    return compare(base, mut, raw_rows, cut)


def mutated_future_differs(ctx, raw_rows, cut):
    """Sanity: the mutation really changed something after the cut-off."""
    c2, rows2 = mutate_future(ctx, raw_rows, cut)
    return sum(1 for a, b in zip(raw_rows, rows2) if a != b)
