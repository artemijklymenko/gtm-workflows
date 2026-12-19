"""Small builders for synthetic rows and stubs used by several test files."""
from webinarflow.common import load_config

WEBINAR = {"webinar_id": "w-test", "title": "Test webinar", "topic": "logistics", "start": "2026-02-17T10:00:00", "end": "2026-02-17T11:00:00", "duration_minutes": "60"}


def raw(reg_id="R1", email="a.b@firm.example", name="Alex B.", company="Firm", title="Manager", at="2026-02-10T09:00:00", attended="yes", minutes="30",
        tool="", rep="", tl="", question="", webinar_id="w-test"):
    return {"reg_id": reg_id, "webinar_id": webinar_id, "email": email, "name": name, "company": company, "job_title": title, "registered_at": at, "attended": attended,
            "minutes_watched": minutes, "poll_current_tool": tool, "poll_replacing": rep, "poll_timeline": tl, "question": question, "updated_at": ""}


def reg(**kw):
    """A registrant dict as intake produces it."""
    base = {"person_key": "w-test|a.b@firm.example", "email": "a.b@firm.example", "emails": ["a.b@firm.example"], "name": "Alex B.", "company": "Firm", "job_title": "Manager",
            "registered_at": "2026-02-10T09:00:00", "attended": True, "minutes": 30, "poll_current_tool": "", "poll_replacing": "", "poll_timeline": "", "question": "",
            "reg_ids": ["R1"], "merge_notes": []}
    base.update(kw)
    return base


def cfg():
    return load_config()


class StubCRM:
    """Just enough of CRMState for classification and routing tests."""

    def __init__(self, open_deals=None, customers=None):
        self.accounts = {"A1": {"account_id": "A1", "name": "Clearwell Technical Services", "segment_id": "LOG_MM", "created_date": "2025-01-01"},
                         "A2": {"account_id": "A2", "name": "Kingsmead Cross Field Services", "segment_id": "FS_SMB", "created_date": "2025-01-01"}}
        self.segments = {"LOG_MM": {"vertical": "Logistics"}, "FS_SMB": {"vertical": "Field Services"}}
        self.reps = {"R04": {"name": "Jonas Weiler"}, "R12": {"name": "Ola Berg"}, "R18": {"name": "Rafael Costa"}, "R13": {"name": "Daria Kovalenko"}}
        self._deals = open_deals or {}
        self._cust = customers or {}

    def open_deal(self, a, at):
        return self._deals.get(a)

    def customer_at(self, a, at):
        return self._cust.get(a)

    def rep_name(self, r):
        return self.reps[r]["name"] if r in self.reps else ""

    def segment_for(self, vertical, employees):
        if vertical == "Logistics" and employees >= 101:
            return "LOG_MM"
        if vertical == "Field Services" and employees <= 100:
            return "FS_SMB"
        return None


DEAL = {"deal_id": "D1", "stage": "Proposal", "amount_eur": 50000.0, "owner_ae_id": "R04", "source": "inbound"}
CUSTOMER = {"customer_id": "C1", "account_id": "A1", "csm_id": "R18", "status": "active", "contract_start_date": "2025-01-01"}
MATCHED = {"status": "matched", "method": "domain", "account_id": "A1", "contact_id": "", "guess_account_id": "", "guess_score": 0.0, "reason": "", "domain_kind": "business"}
