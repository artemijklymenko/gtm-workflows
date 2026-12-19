"""Renewal calendar: notice deadline, act-by date and status for every contract."""
from datetime import timedelta

from .config import add_months
from .usage import annual_cost, renewal_cost

STATUSES = ["missed", "act now", "upcoming", "later"]


def status_for(c, cfg):
    asof = cfg["as_of"]
    lead = cfg["renewal"]["lead_days"]
    ren = c["renewal"]
    deadline = ren - timedelta(days=c["notice_days"]) if c["auto_renew"] else None
    act_by = (deadline if deadline else ren) - timedelta(days=lead)
    if deadline is not None and deadline < asof:
        st = "missed"
    elif act_by <= asof:
        st = "act now"
    elif (act_by - asof).days <= cfg["renewal"]["upcoming_days"]:
        st = "upcoming"
    else:
        st = "later"
    return deadline, act_by, st


def effective_date(c, cfg):
    """When a change made through this contract starts to save money. Committed until renewal, and a missed notice means the renewal after."""
    deadline, _, st = status_for(c, cfg)
    return add_months(c["renewal"], c["term_months"]) if st == "missed" else c["renewal"]


def notice_by(c, cfg):
    """Last day to give notice for the renewal the saving lands on. Blank when the contract ends without notice."""
    deadline, _, st = status_for(c, cfg)
    if not c["auto_renew"]:
        return None
    if st == "missed":
        return add_months(c["renewal"], c["term_months"]) - timedelta(days=c["notice_days"])
    return deadline


def act_by_for(c, cfg):
    deadline, act_by, st = status_for(c, cfg)
    if st == "missed":
        nxt = notice_by(c, cfg)
        return nxt - timedelta(days=cfg["renewal"]["lead_days"])
    return act_by


def calendar(data, cfg):
    rows = []
    for tid in sorted(data.contracts):
        c = data.contracts[tid]
        deadline, act_by, st = status_for(c, cfg)
        if st == "missed":
            consequence = "Renews for another term. The next chance to give notice is " + str(notice_by(c, cfg))
        elif c["auto_renew"]:
            consequence = "Renews automatically unless notice is given by the deadline"
        else:
            consequence = "Ends on the renewal date unless renewed"
        rows.append({
            "tool_id": tid, "name": data.tools[tid]["name"], "contract_id": c["contract_id"], "renewal_date": c["renewal"],
            "term_months": c["term_months"], "auto_renew": c["auto_renew"], "notice_days": c["notice_days"],
            "notice_deadline": deadline, "act_by": act_by, "days_to_renewal": (c["renewal"] - cfg["as_of"]).days,
            "days_to_deadline": ((deadline - cfg["as_of"]).days if deadline else None), "status": st,
            "annual_cost": annual_cost(c), "cost_after_uplift": renewal_cost(c), "uplift_pct": c["uplift_pct"],
            "saving_starts": effective_date(c, cfg), "next_notice_by": notice_by(c, cfg), "consequence": consequence,
        })
    order = {s: i for i, s in enumerate(STATUSES)}
    rows.sort(key=lambda r: (order[r["status"]], r["act_by"], r["tool_id"]))
    return rows
