"""Walk-forward backtest: for every Monday, forecast with only what was known, then score against payments actually received."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from . import forecast as fc
from .lateness import History
from .ledger import ZERO
from .util import mondays

VARIANTS = ("A", "B", "C", "B_flat_renewals", "run_rate")
LABEL = {"A": "A: due date", "B": "B: due date plus own lateness", "C": "C: B plus trend",
         "B_flat_renewals": "B with renewals at 100%", "run_rate": "Reference: trailing run-rate"}


def weekly_actuals(ledger):
    """Cash received per payment date."""
    out = defaultdict(lambda: ZERO)
    for lst in ledger.payments.values():
        for d, a, _ in lst:
            out[d] += a
    return out


def actual_between(daily, start, end):
    """Cash received on days start <= d < end."""
    return sum((a for d, a in daily.items() if start <= d < end), ZERO)


def backtest_mondays(cfg):
    first = cfg["window_start"] + timedelta(days=7 * cfg["warm_up_weeks"])
    return list(mondays(first, cfg["as_of"]))


def run(ledger, world, cfg):
    """Returns rows (monday, horizon, variant, forecast, actual) for every Monday whose horizon ends before as_of."""
    daily = weekly_actuals(ledger)
    hz = cfg["horizon_weeks"]
    rr_weeks = cfg["report"]["run_rate_weeks"]
    rows = []
    for m in backtest_mondays(cfg):
        scorable = [h for h in cfg["horizons"] if m + timedelta(days=7 * h) <= cfg["as_of"]]
        if not scorable:
            continue
        snap = ledger.snapshot(m)
        hist = History(snap, world.segment, cfg)
        cums = {v: fc.build(ledger, world, cfg, m, v, snapshot=snap, history=hist).cumulative() for v in ("A", "B", "C")}
        cums["B_flat_renewals"] = fc.build(ledger, world, cfg, m, "B", snapshot=snap, history=hist, renewal_weighting=False).cumulative()
        past = actual_between(daily, m - timedelta(days=7 * rr_weeks), m)
        for h in scorable:
            actual = actual_between(daily, m, m + timedelta(days=7 * h))
            for v in ("A", "B", "C", "B_flat_renewals"):
                rows.append((m, h, v, cums[v][h - 1], actual))
            rows.append((m, h, "run_rate", past / rr_weeks * h, actual))
    return rows


def metrics(rows):
    """WAPE, bias and counts by (variant, horizon)."""
    acc = defaultdict(lambda: [ZERO, ZERO, ZERO, 0])
    for m, h, v, f, a in rows:
        x = acc[(v, h)]
        x[0] += abs(f - a)
        x[1] += f - a
        x[2] += a
        x[3] += 1
    out = {}
    for k, (abs_err, signed, act, n) in acc.items():
        out[k] = {"wape": float(abs_err / act) if act else None, "bias": float(signed / act) if act else None,
                  "n": n, "actual": act}
    return out


def pick_method(met, horizon=4):
    """The method with the lowest error at the given horizon among A, B and C."""
    return min(("A", "B", "C"), key=lambda v: (met[(v, horizon)]["wape"], v))


def error_by_basis(ledger, world, cfg, method, horizon=4):
    """Where the invoice-level error comes from, for one method and one horizon.
    Groups: invoices of customers with their own history, invoices dated from the segment or company figure, cash not yet invoiced.
    Returns shares of the summed absolute error and of the summed forecast."""
    err = {"own history": ZERO, "segment or company figure": ZERO, "not yet invoiced": ZERO}
    fval = {k: ZERO for k in err}
    for m in backtest_mondays(cfg):
        end = m + timedelta(days=7 * horizon)
        if end > cfg["as_of"]:
            continue
        snap = ledger.snapshot(m)
        hist = History(snap, world.segment, cfg)
        fcst = fc.build(ledger, world, cfg, m, method, snapshot=snap, history=hist)
        f_new = ZERO
        per = {}
        for ln in fcst.lines:
            if not ln.invoice_id:
                if ln.week and ln.week <= horizon:
                    f_new += ln.amount
                continue
            per[ln.invoice_id] = (ln.amount if ln.week and ln.week <= horizon else ZERO, "own history" if ln.basis == "customer" else "segment or company figure")
        a_new = ZERO
        paid = {}
        for iid, lst in ledger.payments.items():
            a = sum((x[1] for x in lst if m <= x[0] < end), ZERO)
            if a:
                paid[iid] = a
        for iid, a in paid.items():
            if iid not in snap:
                a_new += a
        for iid, (f, grp) in per.items():
            err[grp] += abs(f - paid.get(iid, ZERO))
            fval[grp] += f
        err["not yet invoiced"] += abs(f_new - a_new)
        fval["not yet invoiced"] += f_new
    te, tf = sum(err.values(), ZERO), sum(fval.values(), ZERO)
    return {k: {"error_share": float(err[k] / te) if te else 0.0, "forecast_share": float(fval[k] / tf) if tf else 0.0} for k in err}
