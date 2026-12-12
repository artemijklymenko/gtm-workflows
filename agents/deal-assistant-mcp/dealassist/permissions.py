"""Who may call which tool, and which rows they may see. The only place scope is decided.

Two layers, both here:
* MATRIX: a role either may call a tool or may not. The server checks this before any tool runs.
* ScopedData: every table a tool reads comes through it, already cut down to what the caller may see. Tools never get the
  raw tables, so a new tool cannot forget a check, and a total or a count can only ever cover visible rows.

The caller id is a stand-in for the chat tool's sign-in. A real deployment passes the signed-in user, never a value the
model chose.
"""
from dataclasses import dataclass

TOOLS = ("find_deals", "get_deal", "get_account", "pipeline_summary", "deals_needing_attention", "renewals_due",
         "pipeline_changes", "propose_deal_update", "list_my_pending_approvals", "approve", "reject")
WRITE_TOOLS = ("propose_deal_update", "approve", "reject")

ROLE_KEYS = {"Account Executive": "ae", "Sales Manager": "manager", "VP Sales": "vp", "RevOps Lead": "revops",
             "Head of Finance": "finance", "Customer Success Manager": "csm", "SDR": "sdr"}
ROLE_LABELS = {"ae": "Account executive", "manager": "Sales manager", "vp": "VP Sales", "revops": "RevOps lead",
               "finance": "Head of Finance", "csm": "Customer success manager", "sdr": "SDR", "none": "Unknown id"}
ROLES = tuple(ROLE_LABELS)

_READ = ("find_deals", "get_deal", "pipeline_summary", "deals_needing_attention", "pipeline_changes")
_ALL = {t: "all" for t in TOOLS}


def _row(scope, **special):
    row = {t: "denied" for t in TOOLS}
    for t in _READ + ("get_account", "renewals_due"):
        row[t] = scope
    row.update(special)
    return row


# Cell values: own, team, all (rows), proposals (only proposals the caller made or may decide), denied.
MATRIX = {
    "ae": _row("own", propose_deal_update="own", list_my_pending_approvals="own", approve="own", reject="own"),
    "manager": _row("team", propose_deal_update="team", list_my_pending_approvals="team", approve="team", reject="team"),
    "vp": _row("all", propose_deal_update="all", list_my_pending_approvals="proposals"),
    "revops": _row("all", propose_deal_update="all", list_my_pending_approvals="proposals"),
    "finance": _row("all"),
    "csm": {**{t: "denied" for t in TOOLS}, "get_account": "own", "renewals_due": "own"},
    "sdr": {t: "denied" for t in TOOLS},
    "none": {t: "denied" for t in TOOLS},
}
CELL_TEXT = {"own": "own rows", "team": "team rows", "all": "all rows", "proposals": "own proposals", "denied": "no"}


class AccessDenied(Exception):
    """The role may not call this tool. `code` is stable and goes to the audit log."""
    code = "role_not_allowed"


@dataclass(frozen=True)
class Caller:
    rep_id: str
    name: str
    role: str                       # one of ROLES

    @classmethod
    def from_id(cls, dataset, rep_id):
        rep = dataset.reps.get(rep_id)
        if rep is None:
            return cls(str(rep_id), "unknown", "none")
        return cls(rep_id, rep["name"], ROLE_KEYS.get(rep["role"], "none"))


def allowed(role, tool):
    return MATRIX.get(role, MATRIX["none"]).get(tool, "denied") != "denied"


def check_role(caller, tool):
    if not allowed(caller.role, tool):
        raise AccessDenied(f"{ROLE_LABELS.get(caller.role, caller.role)} may not use {tool}")


class ScopedData:
    """Read access to the tables, cut down to the caller's scope. Built per caller."""

    def __init__(self, dataset, caller, overlay):
        self._ds = dataset
        self.caller = caller
        self._overlay = overlay
        self._by_deal = overlay.by_deal()
        self.problems = list(overlay.problems)
        self._owners = self._owner_ids()
        self._deals = None
        self._accounts = None
        self._customers = None

    # ---- who is in scope ----------------------------------------------------------------------------------------

    def _owner_ids(self):
        c, ds = self.caller, self._ds
        if c.role in ("vp", "revops", "finance"):
            return {r for r, v in ds.reps.items() if v["role"] == "Account Executive"}
        if c.role == "ae":
            return {c.rep_id}
        if c.role == "manager":
            return {r for r, v in ds.reps.items() if v["manager_id"] == c.rep_id and v["role"] == "Account Executive"}
        return set()

    def owner_ids(self):
        """Rep ids whose deals the caller may see, sorted."""
        return sorted(self._owners)

    def can_see_owner(self, rep_id):
        return rep_id in self._owners

    # ---- rows ---------------------------------------------------------------------------------------------------

    def deals(self):
        """Visible deals with overlay changes applied, in deal id order."""
        if self._deals is None:
            self._deals = [self._overlay.effective(d, self._by_deal.get(d["deal_id"], [])) for _, d in sorted(self._ds.deals.items())
                           if d["owner_ae_id"] in self._owners]
            self._deal_index = {d["deal_id"]: d for d in self._deals}
        return self._deals

    def deal(self, deal_id):
        """The visible deal, or None. A deal that exists but is out of scope gives the same None as one that does not exist."""
        self.deals()
        return self._deal_index.get(deal_id)

    def accounts(self):
        if self._accounts is None:
            ds = self._ds
            ids = {d["account_id"] for d in self.deals()}
            ids |= {a for a, v in ds.accounts.items() if v["owner_ae_id"] in self._owners}
            if self.caller.role == "csm":
                ids = {c["account_id"] for c in ds.customers.values() if c["csm_id"] == self.caller.rep_id}
            self._accounts = {a: ds.accounts[a] for a in sorted(ids) if a in ds.accounts}
        return self._accounts

    def account(self, account_id):
        return self.accounts().get(account_id)

    def customers(self):
        if self._customers is None:
            vis = self.accounts()
            if self.caller.role == "csm":
                self._customers = {k: v for k, v in sorted(self._ds.customers.items()) if v["csm_id"] == self.caller.rep_id}
            else:
                self._customers = {k: v for k, v in sorted(self._ds.customers.items()) if v["account_id"] in vis}
        return self._customers

    def customer(self, customer_id):
        return self.customers().get(customer_id)

    # ---- details of rows already known to be visible --------------------------------------------------------------

    def _need_deal(self, deal_id):
        if self.deal(deal_id) is None:
            raise KeyError(deal_id)

    def snapshots(self, deal_id):
        self._need_deal(deal_id)
        return self._ds.snapshots.get(deal_id, [])

    def history(self, deal_id):
        self._need_deal(deal_id)
        return self._ds.history.get(deal_id, [])

    def notes(self, deal_id):
        self._need_deal(deal_id)
        return self._ds.notes_for(deal_id)

    def pushes(self, deal_id, min_days):
        self._need_deal(deal_id)
        return self._ds.pushes(deal_id, min_days)

    def health(self, customer_id):
        if self.customer(customer_id) is None:
            raise KeyError(customer_id)
        return self._ds.health.get(customer_id)

    # ---- reference data that is not scoped: names and quotas of reps, segment names ----------------------------------

    def rep_name(self, rep_id):
        return self._ds.rep_name(rep_id)

    def manager_of(self, rep_id):
        return self._ds.manager_of(rep_id)

    def segment_name(self, segment_id):
        return self._ds.segments.get(segment_id, "unknown")

    def segment_ids(self):
        return sorted(self._ds.segments)

    def quota(self, rep_id):
        """Annual quota of an owner the caller may see, else None."""
        if rep_id not in self._owners:
            return None
        return self._ds.reps[rep_id]["annual_quota_eur"]

    def snapshot_dates(self):
        return self._ds.snapshot_dates

    def rep_lookup(self, text):
        """Resolve a rep id or full name (any case) to a rep id, or None. Rep names are not scoped."""
        t = str(text).strip().casefold()
        for rid, rep in self._ds.reps.items():
            if t in (rid.casefold(), rep["name"].casefold()):
                return rid
        return None

    def data_notes(self):
        n = []
        if self._ds.quarantine:
            n.append(f"{len(self._ds.quarantine)} shared-data rows were quarantined and are left out")
        if self._ds.notes_missing:
            n.append("the notes file is missing, so no notes are shown")
        n.extend(self.problems)
        return n

    def authority(self, deal):
        """(owner id, manager id) who may decide a proposal on this deal."""
        return deal["owner_ae_id"], self._ds.manager_of(deal["owner_ae_id"])
