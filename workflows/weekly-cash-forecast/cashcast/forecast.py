"""The forecast for one Monday: every open invoice and every future invoice becomes a dated, weighted line."""
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from .contracts import periods
from .lateness import History, round_half_up
from .ledger import ZERO
from .util import cents

METHODS = ("A", "B", "C")
CATEGORIES = ("invoiced_expected", "invoiced_at_risk", "scheduled", "renewal")
CATEGORY_LABEL = {"invoiced_expected": "Invoiced and expected", "invoiced_at_risk": "Invoiced and at risk",
                  "scheduled": "Scheduled, not yet invoiced", "renewal": "Renewals, weighted"}


@dataclass(frozen=True)
class Line:
    key: tuple
    customer_id: str
    invoice_id: str          # blank for a line not yet invoiced
    category: str
    due_date: object
    expected_date: object
    amount_full: Decimal
    weight: Decimal
    amount: Decimal          # weighted, cents
    week: object             # 1..horizon, or None when beyond the horizon
    basis: str               # customer | segment | company | none


class Forecast:
    def __init__(self, cut, method, lines, history, horizon):
        self.cut, self.method, self.lines, self.history, self.horizon = cut, method, lines, history, horizon

    def by_week(self):
        out = {c: [ZERO] * self.horizon for c in CATEGORIES}
        for ln in self.lines:
            if ln.week:
                out[ln.category][ln.week - 1] += ln.amount
        return out

    def total(self, weeks=None):
        weeks = weeks or self.horizon
        return sum((ln.amount for ln in self.lines if ln.week and ln.week <= weeks), ZERO)

    def cumulative(self):
        """Cash expected by the end of week 1, 2, ... horizon."""
        wk = [ZERO] * self.horizon
        for ln in self.lines:
            if ln.week:
                wk[ln.week - 1] += ln.amount
        out, run = [], ZERO
        for x in wk:
            run += x
            out.append(run)
        return out


def week_of(cut, d, horizon):
    w = (d - cut).days // 7 + 1
    return w if 1 <= w <= horizon else None


def renewal_likelihood(world, cid, cut, cfg):
    """Returns (probability, reason). 0 for a customer known to have churned."""
    rc = cfg["renewal"]
    if world.churned_known(cid, cut):
        return Decimal("0"), "known churned"
    p = rc["base_downgraded"] if world.downgrade_known(cid, cut) else rc["base"]
    notes = ["downgraded" if world.downgrade_known(cid, cut) else "base"]
    row = world.latest_health(cid, cut)
    use = world.usage_share(row)
    if use is not None:
        if use < rc["usage_low"]:
            p -= rc["usage_low_penalty"]
            notes.append("usage under 60%")
        elif use < rc["usage_mid"]:
            p -= rc["usage_mid_penalty"]
            notes.append("usage under 75%")
    late = world.days_late_90(row)
    if late is not None:
        if late >= rc["late_high_days"]:
            p -= rc["late_high_penalty"]
            notes.append("late 15+ days")
        elif late >= rc["late_mid_days"]:
            p -= rc["late_mid_penalty"]
            notes.append("late 5+ days")
    p = max(rc["floor"], p)
    return Decimal(str(round(p, 2))), ", ".join(notes)


def build(ledger, world, cfg, cut, method, snapshot=None, history=None, renewal_weighting=True):
    """Forecast made on the Monday cut, from rows dated before it."""
    if method not in METHODS:
        raise ValueError(f"unknown method {method}")
    hz = cfg["horizon_weeks"]
    snap = snapshot if snapshot is not None else ledger.snapshot(cut)
    hist = history if history is not None else History(snap, world.segment, cfg)
    ar = cfg["at_risk"]
    floor = cfg["lateness"]["overdue_floor_days"]
    lines = []

    def shift(cid):
        if method == "A":
            return 0, "none"
        days, basis = hist.typical(cid)
        if method == "C":
            days += hist.trend(cid)
        return round_half_up(days), basis

    for iid in sorted(snap):
        s = snap[iid]
        if s.closed or s.balance <= 0:
            continue
        inv = s.invoice
        past = (cut - inv.due_date).days
        at_risk = s.disputed or past > ar["days_past_due"] or world.churned_known(inv.customer_id, cut)
        days, basis = shift(inv.customer_id)
        if at_risk:
            exp, w, cat = cut + timedelta(days=ar["delay_days"]), Decimal(str(ar["weight"])), "invoiced_at_risk"
        else:
            exp = inv.due_date + timedelta(days=days)
            if exp < cut:
                exp = cut if method == "A" else cut + timedelta(days=floor)
            w, cat = Decimal("1"), "invoiced_expected"
        lines.append(Line(inv.key, inv.customer_id, iid, cat, inv.due_date, exp, s.balance, w, cents(s.balance * w), week_of(cut, exp, hz), basis))
    horizon_end = cut + timedelta(days=hz * 7)
    for cid in sorted(ledger.contracts):
        c = ledger.contracts[cid]
        if c.start >= cut:
            continue
        churn = world.churn_date_known(cid, cut)
        dg = world.downgrade_known(cid, cut)
        ps = periods(c, horizon_end, end_date=churn, downgrade_date=dg[0] if dg else None,
                     downgraded_annual=dg[1] if dg else None, first_issue=cut)
        if not ps:
            continue
        days, basis = shift(cid)
        p_renew, _ = renewal_likelihood(world, cid, cut, cfg)
        for p in ps:
            exp = p.due_date + timedelta(days=days)
            if p.kind == "renewal":
                w = p_renew if renewal_weighting else Decimal("1")
                cat = "renewal"
            else:
                w, cat = Decimal("1"), "scheduled"
            lines.append(Line(p.key, cid, "", cat, p.due_date, exp, p.amount, w, cents(p.amount * w), week_of(cut, exp, hz), basis))
    return Forecast(cut, method, lines, hist, hz)
