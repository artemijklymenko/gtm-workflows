"""Reads the four input files, quarantines malformed rows, removes suppressed, stale and duplicate contacts.

Order matters. Suppression is applied first, so a suppressed person never reaches any later step.
The removed-contact list keeps an id, an account and a reason. It does not keep the name or the title.
"""
import re
from datetime import timedelta

from agentkit.guard import clean_text, find_instruction_like

from .common import as_of, parse_date, read_csv
from .taxonomy import SIGNAL_TYPES

CONTACT_COLS = ["contact_id", "account_id", "name", "title", "department", "location", "reports_to", "record_status", "last_verified"]
TARGET_COLS = ["account_id", "name", "segment_id", "country", "employees"]
SUPPRESSION_COLS = ["suppression_id", "contact_id", "reason", "added_date"]
SIGNAL_COLS = ["signal_id", "account_id", "signal_date", "signal_type", "detail", "contact_id"]
SUPPRESSION_REASONS = ("do_not_contact", "open_conversation", "csm_route")


class InputError(Exception):
    """An input file is missing, or lacks a column the build needs. The message names the file."""


def read_input(inputs_dir, name, cols):
    path = inputs_dir / f"{name}.csv"
    try:
        rows = read_csv(path)
    except FileNotFoundError:
        raise InputError(f"input file missing: {name}.csv (expected in {inputs_dir.name}/)")
    except (UnicodeDecodeError, OSError) as e:
        raise InputError(f"input file unreadable: {name}.csv ({type(e).__name__})")
    if rows:
        absent = [c for c in cols if c not in rows[0]]
        if absent:
            raise InputError(f"{name}.csv is missing columns: {', '.join(absent)}")
    else:
        # an empty file may still have a header, or nothing at all
        header = path.read_text().splitlines()[:1]
        if header and any(c not in header[0] for c in cols):
            raise InputError(f"{name}.csv is missing columns: {', '.join(c for c in cols if c not in header[0])}")
    return rows


def id_key(value):
    """A contact id as compared against the suppression list: no spaces, any case."""
    return re.sub(r"\s+", "", str(value or "")).casefold()


def reason_key(value):
    return re.sub(r"[\s-]+", "_", str(value or "").strip().lower())


def _norm_key(text):
    return re.sub(r"\s+", " ", clean_text(text, 200)).casefold()


def load_inputs(build, cfg):
    """Returns a dict: targets, contacts, removed, quarantine, signals, signal_log, notes."""
    inputs = build / "inputs"
    today = as_of(cfg)
    rules = cfg["rules"]
    targets = read_input(inputs, "target_list", TARGET_COLS)
    contacts = read_input(inputs, "contacts", CONTACT_COLS)
    sup_rows = read_input(inputs, "suppression", SUPPRESSION_COLS)
    signals = read_input(inputs, "signals", SIGNAL_COLS)
    notes, quarantine, removed = [], [], []
    for name, rows in (("target_list", targets), ("contacts", contacts), ("suppression", sup_rows), ("signals", signals)):
        if not rows:
            notes.append(f"{name}.csv has no rows")
    target_ids = {t["account_id"] for t in targets}

    # suppression table. A row with a contact id always suppresses that person: an unreadable reason must not let the person through.
    suppressed = {}
    for i, r in enumerate(sup_rows, 2):
        key, reason = id_key(r.get("contact_id")), reason_key(r.get("reason"))
        if not key:
            quarantine.append({"file": "suppression.csv", "line": i, "reason": "no contact id", "ref": ""})
            continue
        if reason not in SUPPRESSION_REASONS:
            quarantine.append({"file": "suppression.csv", "line": i, "reason": "unknown reason, the contact is suppressed anyway", "ref": (r.get("contact_id") or "").strip()})
            reason = "unreadable_reason"
        suppressed.setdefault(key, reason)
    contact_keys = {id_key(r.get("contact_id")) for r in contacts}
    for i, r in enumerate(sup_rows, 2):
        key = id_key(r.get("contact_id"))
        if key and key not in contact_keys:
            quarantine.append({"file": "suppression.csv", "line": i, "reason": "suppression for a contact that is not in the directory", "ref": (r.get("contact_id") or "").strip()})
    # the same person can sit in the directory twice under two ids: suppression follows the account and the name
    people = {}
    for r in contacts:
        key = id_key(r.get("contact_id"))
        if key in suppressed and _norm_key(r.get("name") or ""):
            people.setdefault((_norm_key(r.get("account_id") or ""), _norm_key(r["name"])), suppressed[key])

    kept = []
    for i, r in enumerate(contacts, 2):
        cid = (r.get("contact_id") or "").strip()
        acct = (r.get("account_id") or "").strip()
        person = (_norm_key(acct), _norm_key(r.get("name") or ""))
        if id_key(cid) in suppressed:                           # first, before anything else
            removed.append({"contact_id": cid, "account_id": acct, "reason": f"suppressed_{suppressed[id_key(cid)]}", "detail": "on the suppression list"})
            continue
        if person in people:
            removed.append({"contact_id": cid, "account_id": acct, "reason": f"suppressed_{people[person]}", "detail": "same account and name as a suppressed contact"})
            continue
        problem = None
        if not cid:
            problem = "no contact id"
        elif acct not in target_ids:
            problem = "account is not on the target list"
        elif not (r.get("name") or "").strip():
            problem = "no name"
        elif parse_date(r.get("last_verified")) is None:
            problem = "last_verified is not a date"
        if problem:
            quarantine.append({"file": "contacts.csv", "line": i, "reason": problem, "ref": cid or acct})
            continue
        kept.append(r)

    # stale records
    fresh = []
    for r in kept:
        verified = parse_date(r["last_verified"])
        if (r.get("record_status") or "").strip() == "left_company":
            removed.append({"contact_id": r["contact_id"], "account_id": r["account_id"], "reason": "stale_left_company", "detail": "directory says the person left"})
        elif verified < today - timedelta(days=rules["stale_days"]):
            removed.append({"contact_id": r["contact_id"], "account_id": r["account_id"], "reason": "stale_not_verified",
                            "detail": f"last verified {(today - verified).days} days before the as-of date"})
        else:
            fresh.append(r)

    # duplicates: same account, name and title. Keep the most recently verified, ties to the lowest id.
    groups = {}
    for r in fresh:
        key = (r["account_id"], _norm_key(r["name"]), _norm_key(r["title"]))
        groups.setdefault(key, []).append(r)
    final = []
    for key in sorted(groups):
        g = sorted(groups[key], key=lambda r: (-parse_date(r["last_verified"]).toordinal(), r["contact_id"]))
        final.append(g[0])
        for r in g[1:]:
            removed.append({"contact_id": r["contact_id"], "account_id": r["account_id"], "reason": "duplicate", "detail": f"same name and title as {g[0]['contact_id']}"})
    final.sort(key=lambda r: (r["account_id"], r["contact_id"]))
    removed.sort(key=lambda r: (r["reason"], r["contact_id"]))

    # signals
    valid, log = [], []
    for i, s in enumerate(signals, 2):
        sid = (s.get("signal_id") or "").strip()
        date = parse_date(s.get("signal_date"))
        entry = {"signal_id": sid, "account_id": s.get("account_id", ""), "signal_type": s.get("signal_type", ""), "signal_date": s.get("signal_date", ""),
                 "flagged": bool(find_instruction_like(s.get("detail", "")))}
        if s.get("account_id") not in target_ids:
            entry.update(status="quarantined", reason="account is not on the target list")
        elif s.get("signal_type") not in SIGNAL_TYPES:
            entry.update(status="quarantined", reason="unknown signal type")
        elif date is None:
            entry.update(status="quarantined", reason="signal date is not a date")
        elif date > today:
            entry.update(status="held", reason="dated after the as-of date, treated as late-arriving")
        elif (today - date).days > rules["signal_max_age_days"]:
            entry.update(status="ignored", reason=f"older than {rules['signal_max_age_days']} days")
        else:
            entry.update(status="accepted", reason="")
            valid.append({**s, "date": date, "detail_clean": clean_text(s.get("detail", ""), 200), "flagged": entry["flagged"]})
        if entry["status"] == "quarantined":
            quarantine.append({"file": "signals.csv", "line": i, "reason": entry["reason"], "ref": sid})
        log.append(entry)
    return {"targets": targets, "contacts": final, "removed": removed, "quarantine": quarantine, "signals": valid, "signal_log": log,
            "notes": notes, "counts": {"contact_rows": len(contacts), "suppression_rows": len(sup_rows), "signal_rows": len(signals)}}
