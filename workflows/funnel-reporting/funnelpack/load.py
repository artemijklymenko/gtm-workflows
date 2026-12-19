"""Read the shared files, check every row, and keep the bad ones with a reason."""
import csv
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

STAGES = ["Discovery", "Qualified", "Solution Fit", "Proposal", "Negotiation"]
WON = "Closed Won"
LOST = "Closed Lost"
# Position in the funnel. Closed Won sits after Negotiation. Closed Lost is an exit, not a position.
STAGE_INDEX = {s: i for i, s in enumerate(STAGES)}
STAGE_INDEX[WON] = len(STAGES)
SOURCES = ["inbound", "outbound_sdr", "partner", "expansion"]
COHORTS = ["in_window", "pre_window", "legacy_customer"]
OUTCOMES = ["won", "lost", "open"]


class InputError(Exception):
    """A whole input is unusable. The message is meant for a person."""


@dataclass
class Quarantined:
    file: str
    row: int
    key: str
    reason: str


@dataclass
class Deal:
    deal_id: str
    account_id: str
    owner: str
    segment: str
    source: str
    cohort: str
    created: dt.date
    amount: float
    stage: str
    close: object  # date or None
    outcome: str
    history: list = field(default_factory=list)  # list of Move, sorted by change_seq
    expected: object = None  # expected close date of an open deal, as entered by the rep

    @property
    def creation_amount(self):
        return self.history[0].amount if self.history else self.amount


@dataclass
class Move:
    seq: int
    from_stage: str
    to_stage: str
    at: dt.datetime
    amount: float


def read_table(path, required):
    """Return [(row number, dict)]. Raise InputError with a plain message when the file cannot be used."""
    path = Path(path)
    if not path.is_file():
        raise InputError("Input file not found: %s. The pack cannot be built without it." % path.name)
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        if not header:
            raise InputError("Input file %s is empty." % path.name)
        missing = [c for c in required if c not in header]
        if missing:
            raise InputError("Input file %s is missing column(s): %s." % (path.name, ", ".join(missing)))
        rows = [(i, r) for i, r in enumerate(reader, start=2)]
    if not rows:
        raise InputError("Input file %s has a header and no rows." % path.name)
    return rows


def _date(text):
    return dt.date.fromisoformat(text.strip())


def _timestamp(text):
    return dt.datetime.fromisoformat(text.strip())


def load_deals(path, segments, accounts=None, as_of=None, max_amount=None):
    """Check each deals row. Returns (deals, quarantined).

    as_of: a deal created after this date is quarantined. max_amount: a larger amount is quarantined."""
    cols = ["deal_id", "account_id", "owner_ae_id", "segment_id", "source", "cohort", "created_date",
            "amount_eur", "current_stage", "close_date", "outcome"]
    deals, bad, seen = [], [], set()
    for n, r in read_table(path, cols):
        key = (r.get("deal_id") or "").strip()

        def reject(reason):
            bad.append(Quarantined("deals.csv", n, key, reason))

        if not key:
            reject("deal_id is blank")
            continue
        if key in seen:
            reject("deal_id appears more than once, first row kept")
            continue
        try:
            created = _date(r["created_date"])
        except ValueError:
            reject("created_date is not a date")
            continue
        try:
            amount = float(r["amount_eur"])
        except ValueError:
            reject("amount_eur is not a number")
            continue
        if not amount > 0:
            reject("amount_eur is not above zero")
            continue
        if max_amount is not None and amount > max_amount:
            reject("amount_eur is above the limit of %s" % format(int(max_amount), ","))
            continue
        if as_of is not None and created > as_of:
            reject("created_date is after the as-of date")
            continue
        if r["source"] not in SOURCES:
            reject("unknown source '%s'" % r["source"])
            continue
        if r["cohort"] not in COHORTS:
            reject("unknown cohort '%s'" % r["cohort"])
            continue
        if r["outcome"] not in OUTCOMES:
            reject("unknown outcome '%s'" % r["outcome"])
            continue
        if r["current_stage"] not in STAGE_INDEX and r["current_stage"] != LOST:
            reject("unknown stage '%s'" % r["current_stage"])
            continue
        if r["segment_id"] not in segments:
            reject("unknown segment '%s'" % r["segment_id"])
            continue
        if accounts is not None and accounts.get(r["account_id"]) not in (None, r["segment_id"]):
            reject("segment differs from the account's segment")
            continue
        stage_for_outcome = {"won": WON, "lost": LOST}
        if r["outcome"] in stage_for_outcome and r["current_stage"] != stage_for_outcome[r["outcome"]]:
            reject("outcome '%s' does not match stage '%s'" % (r["outcome"], r["current_stage"]))
            continue
        if r["outcome"] == "open" and r["current_stage"] in (WON, LOST):
            reject("outcome open but stage is closed")
            continue
        close = None
        if r["outcome"] != "open":
            try:
                close = _date(r["close_date"])
            except ValueError:
                reject("closed deal without a valid close_date")
                continue
            if close < created:
                reject("close_date is before created_date")
                continue
        expected = None
        if r["outcome"] == "open":
            try:
                expected = _date(r["close_date"])
            except ValueError:
                expected = None
        seen.add(key)
        deals.append(Deal(key, r["account_id"], r["owner_ae_id"], r["segment_id"], r["source"], r["cohort"],
                          created, amount, r["current_stage"], close, r["outcome"], expected=expected))
    return deals, bad


def attach_history(deals, path):
    """Attach stage moves to deals. Returns (deals with usable history, quarantined)."""
    cols = ["deal_id", "change_seq", "from_stage", "to_stage", "changed_at", "amount_eur"]
    by_id = {d.deal_id: d for d in deals}
    moves, bad, seen = {}, [], set()
    for n, r in read_table(path, cols):
        key = (r.get("deal_id") or "").strip()

        def reject(reason):
            bad.append(Quarantined("deal_stage_history.csv", n, key, reason))

        if key not in by_id:
            reject("deal_id is not in the deals file")
            continue
        try:
            seq = int(r["change_seq"])
            at = _timestamp(r["changed_at"])
            amount = float(r["amount_eur"])
        except ValueError:
            reject("change_seq, changed_at or amount_eur is not valid")
            continue
        if r["to_stage"] not in STAGE_INDEX and r["to_stage"] != LOST:
            reject("unknown to_stage '%s'" % r["to_stage"])
            continue
        if r["from_stage"] and r["from_stage"] not in STAGE_INDEX and r["from_stage"] != LOST:
            reject("unknown from_stage '%s'" % r["from_stage"])
            continue
        if (key, seq) in seen:
            reject("change_seq repeats for this deal, first row kept")
            continue
        seen.add((key, seq))
        moves.setdefault(key, []).append(Move(seq, r["from_stage"], r["to_stage"], at, amount))
    kept = []
    for d in deals:
        ms = sorted(moves.get(d.deal_id, []), key=lambda m: m.seq)
        reason = None
        if not ms:
            reason = "deal has no stage history"
        elif ms[0].from_stage != "" or ms[0].to_stage != STAGES[0]:
            reason = "history does not start at Discovery"
        elif d.outcome != "open" and ms[-1].to_stage != (WON if d.outcome == "won" else LOST):
            reason = "history ends in '%s' but the deal outcome is %s" % (ms[-1].to_stage, d.outcome)
        elif d.outcome == "open" and ms[-1].to_stage in (WON, LOST):
            reason = "history ends closed but the deal is open"
        if reason:
            bad.append(Quarantined("deal_stage_history.csv", 0, d.deal_id, reason))
            continue
        d.history = ms
        kept.append(d)
    return kept, bad


def history_anomalies(deals):
    """Deals whose stage history timestamps are not in time order. Kept, counted."""
    out = []
    for d in deals:
        times = [m.at for m in d.history]
        if any(b < a for a, b in zip(times, times[1:])):
            out.append(d.deal_id)
    return out


def snapshot_dates(path):
    """Distinct snapshot dates, sorted, plus a row count per date."""
    counts = {}
    for n, r in read_table(path, ["snapshot_date", "deal_id", "stage", "amount_eur", "expected_close_date"]):
        try:
            d = _date(r["snapshot_date"])
        except ValueError:
            continue
        counts[d] = counts.get(d, 0) + 1
    return counts


def load_snapshot(path, date):
    """Rows of one snapshot as dicts with parsed amount and expected date."""
    out = []
    for n, r in read_table(path, ["snapshot_date", "deal_id", "stage", "amount_eur", "expected_close_date"]):
        if r["snapshot_date"] == date.isoformat():
            try:
                out.append({"deal_id": r["deal_id"], "stage": r["stage"], "amount": float(r["amount_eur"]),
                            "expected": _date(r["expected_close_date"])})
            except ValueError:
                continue
    return out


def load_segments(path):
    return {r["segment_id"]: r["name"] for _, r in read_table(path, ["segment_id", "name"])}


def load_accounts(path):
    return {r["account_id"]: r["segment_id"] for _, r in read_table(path, ["account_id", "segment_id"])}


def load_reps(path):
    reps = {}
    for _, r in read_table(path, ["rep_id", "name", "role", "annual_quota_eur"]):
        q = r["annual_quota_eur"].strip()
        reps[r["rep_id"]] = {"name": r["name"], "role": r["role"], "quota": float(q) if q else None}
    return reps
