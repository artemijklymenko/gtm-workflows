"""Small CRM states for unit tests."""
from datetime import date

from dqmon.config import load_config
from dqmon.crmio import State
from dqmon.rules import load_rules

CFG = load_config()
RULES = load_rules()
DAY = date(2026, 11, 20)


def account(i="A1", **kw):
    r = {"account_id": i, "name": "Northfold Maintenance", "domain": "northfold.example", "city": "Berlin", "country": "Germany",
         "industry": "Facilities Maintenance", "phone": "+49 301 234 567", "segment_id": "FS_MM", "employees": "200", "owner_id": "R04",
         "lifecycle": "prospect", "created_date": "2026-01-01", "last_activity_date": "2026-11-01", "do_not_contact": "false"}
    r.update(kw)
    r["account_id"] = i
    return r


def contact(i="K1", acc="A1", **kw):
    r = {"contact_id": i, "account_id": acc, "name": "Mira K.", "role_label": "Operations Manager", "is_decision_maker": "false",
         "email": "mira.k@northfold.example", "phone": "+49 301 111 222", "country": "Germany", "do_not_contact": "false",
         "created_date": "2026-02-01", "last_activity_date": "2026-11-01"}
    r.update(kw)
    r["contact_id"] = i
    return r


def deal(i="D1", acc="A1", **kw):
    r = {"deal_id": i, "account_id": acc, "owner_id": "R04", "stage": "Proposal", "outcome": "open", "amount_eur": "20000",
         "close_date": "2026-12-20", "next_step": "Send quote", "created_date": "2026-09-01", "last_activity_date": "2026-11-15"}
    r.update(kw)
    r["deal_id"] = i
    return r


def users():
    rows = [("R02", "Sales Manager", "R01", "true"), ("R04", "Account Executive", "R02", "true"), ("R05", "Account Executive", "R02", "true"),
            ("R09", "Account Executive", "R03", "false"), ("R03", "Sales Manager", "R01", "true"), ("R12", "SDR", "R01", "true"),
            ("R17", "RevOps Lead", "R01", "true"), ("R01", "VP Sales", "", "true")]
    return {r[0]: {"rep_id": r[0], "name": "Rep " + r[0], "role": r[1], "manager_id": r[2], "active": r[3], "deactivated_on": ""} for r in rows}


def state(accounts=(), contacts=(), deals=(), enrol=()):
    s = State()
    s.users = users()
    s.accounts = {a["account_id"]: a for a in (accounts or [account()])}
    s.contacts = {c["contact_id"]: c for c in contacts}
    s.deals = {d["deal_id"]: d for d in deals}
    s.enrol = {e["enrolment_id"]: e for e in enrol}
    return s


def enrol(i="E1", con="K1", status="active", owner="R12", seq="SEQ-A"):
    return {"enrolment_id": i, "contact_id": con, "sequence": seq, "owner_id": owner, "status": status}
