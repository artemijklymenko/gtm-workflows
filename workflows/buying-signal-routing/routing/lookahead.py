"""The no-look-ahead check: change everything dated after a cut-off, and see whether any earlier decision moves.

What the check can protect: anything with a date (deals, closes, customers, churn, accounts, do-not-contact flags, leave, signals).
What it cannot protect: account fields that are current-state values with no history in the shared data. These are the account
owner, segment and name, and the fit fields (field workers and tooling). The pipeline reads them as they are today, for every
signal, so a decision before the cut-off can depend on a value that was set after it. `scramble_current_state` and
`blind_spot` show this: changing one of these fields moves decisions that are dated before the cut-off.
"""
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


CURRENT_STATE_FIELDS = ["owner", "segment", "name", "fit fields"]
BLIND_SPOT_CUT = date(2026, 6, 30)


def scramble_current_state(ctx, field):
    """A copy of the context with one current-state field of every account changed (not only the future ones).

    owner and segment move to the next value in sorted order, name and the fit fields move to the next account in sorted order."""
    c = copy.deepcopy(ctx)
    ids = sorted(c.accounts)
    if field in ("owner", "segment"):
        vals = sorted({c.accounts[a][field] for a in ids if c.accounts[a][field]})
        nxt = {v: vals[(i + 1) % len(vals)] for i, v in enumerate(vals)}
        for a in ids:
            c.accounts[a][field] = nxt.get(c.accounts[a][field], c.accounts[a][field])
    elif field == "name":
        names = [c.accounts[a]["name"] for a in ids]
        for a, nm in zip(ids, names[1:] + names[:1]):
            c.accounts[a]["name"] = nm
    elif field == "fit fields":
        fw = [c.accounts[a]["field_workers"] for a in ids]
        tl = [c.accounts[a]["tooling"] for a in ids]
        for a, f, tool in zip(ids, fw[1:] + fw[:1], tl[1:] + tl[:1]):
            c.accounts[a].update(field_workers=f, tooling=tool)
    else:
        raise ValueError(field)
    return c


def blind_spot(ctx, raw_rows, cfg, cut, field):
    """Decisions dated on or before `cut` that move when one current-state field is changed. Returns (moved, compared)."""
    base = run_pipeline(ctx, raw_rows, cfg, simulate=False)
    mut = run_pipeline(scramble_current_state(ctx, field), raw_rows, cfg, simulate=False)
    bad, n = compare(base, mut, raw_rows, cut)
    return len(bad), n
