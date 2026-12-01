"""Small hand-made worlds for stage tests."""
from datetime import date, datetime

from routing.context import Context


def acct(aid, name, owner="R04", seg="LOG_MM", created=date(2025, 1, 1), fw=100, tooling="spreadsheets"):
    return {"account_id": aid, "name": name, "segment": seg, "owner": owner, "created": created,
            "field_workers": fw, "tooling": tooling, "employees": 300}


def deal(did, created, close=None, outcome="open", source="inbound"):
    return {"deal_id": did, "created": created, "close": close, "outcome": outcome, "source": source, "cohort": "in_window"}


REPS = {
    "R02": {"role": "Sales Manager", "manager": "R01", "name": "Manager Two", "segments": []},
    "R04": {"role": "Account Executive", "manager": "R02", "name": "Rep Four", "segments": ["LOG_MM"]},
    "R05": {"role": "Account Executive", "manager": "R02", "name": "Rep Five", "segments": ["LOG_MM", "FS_MM"]},
    "R08": {"role": "Account Executive", "manager": "R02", "name": "Rep Eight", "segments": ["LOG_MM"]},
}


def make_ctx(accounts=None, deals=None, churn=None, dnc=None, domains=None, rep_status=None, reps=None):
    return Context({a["account_id"]: a for a in (accounts or [])}, deals or {}, churn or {}, dnc or {}, domains or {},
                   reps if reps is not None else {k: dict(v) for k, v in REPS.items()}, rep_status or {})


def sig(row=1, feed="news_wire", typ="company_news", name="Alpha Freight", domain="", event="2026-03-02T09:00:00",
        arrived="2026-03-02T12:00:00", detail="Company opens a new depot", sid=None):
    return {"signal_id": sid or f"S{row:06d}", "feed": feed, "type": typ, "name": name, "domain": domain,
            "event_at": datetime.fromisoformat(event), "arrived_at": datetime.fromisoformat(arrived), "detail": detail, "row": row}


def raw(feed="news_wire", typ="company_news", name="Alpha Freight", domain="", event="2026-03-02T09:00:00",
        arrived="2026-03-02T12:00:00", sid="S000001", detail="x"):
    return {"signal_id": sid, "feed": feed, "signal_type": typ, "company_name": name, "domain": domain,
            "event_at": event, "arrived_at": arrived, "detail": detail}
