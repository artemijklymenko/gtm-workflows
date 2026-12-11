"""Reading and writing files. Bad input ends in a clear message or a quarantined row, never a traceback."""
import csv
import json
from copy import deepcopy
from datetime import date
from pathlib import Path

from .config import InputError
from .schema import (ARRIVAL_COLS, DECISION_COLS, EDIT_COLS, TABLES)

BOOL_COLS = {"is_decision_maker", "do_not_contact", "active"}
DATE_COLS = {"created_date", "last_activity_date", "close_date", "deactivated_on", "date", "earliest_day"}
OBJECTS = ("account", "contact", "deal", "user", "enrolment")


def write_csv(path, cols, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([r.get(c, "") if isinstance(r, dict) else r[i] for i, c in enumerate(cols)])


def read_csv(path, columns, id_col=None, quarantine=None, numeric=()):
    """Return a list of row dicts. Missing file or missing column raises InputError. A bad row goes to `quarantine`."""
    path = Path(path)
    q = quarantine if quarantine is not None else []
    if not path.exists():
        raise InputError(f"Input file not found: {path.name}. Run `python workflows/crm-data-quality-monitor/run.py` to create the inputs.")
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        try:
            header = next(rd)
        except StopIteration:
            raise InputError(f"{path.name} is empty (no header row).")
        missing = [c for c in columns if c not in header]
        if missing:
            raise InputError(f"{path.name} is missing column(s): {', '.join(missing)}.")
        rows, seen = [], set()
        for line_no, raw in enumerate(rd, start=2):
            if not raw:
                continue
            if len(raw) != len(header):
                q.append((path.name, line_no, f"expected {len(header)} columns, found {len(raw)}", "|".join(raw)))
                continue
            r = dict(zip(header, raw))
            reason = _row_problem(r, id_col, numeric, seen)
            if reason:
                q.append((path.name, line_no, reason, "|".join(raw)))
                continue
            if id_col:
                seen.add(r[id_col])
            rows.append(r)
    return rows


def _row_problem(r, id_col, numeric, seen):
    if id_col:
        if not r[id_col].strip():
            return f"blank {id_col}"
        if r[id_col] in seen:
            return f"duplicate {id_col} {r[id_col]}"
    for c, v in r.items():
        if c in DATE_COLS and v.strip():
            try:
                date.fromisoformat(v.strip())
            except ValueError:
                return f"bad date in {c}: {v!r}"
        if c in BOOL_COLS and v not in ("true", "false"):
            return f"bad boolean in {c}: {v!r}"
    for c in numeric:
        v = r.get(c, "").strip()
        if v:
            try:
                float(v)
            except ValueError:
                return f"non-numeric {c}: {v!r}"
    return None


class State:
    """The CRM at one moment. Every value is a string, as it would be in an export."""

    def __init__(self):
        self.accounts, self.contacts, self.deals, self.users, self.enrol = {}, {}, {}, {}, {}
        self.merged = {}  # removed id -> survivor id

    def copy(self):
        s = State()
        for a in ("accounts", "contacts", "deals", "users", "enrol", "merged"):
            setattr(s, a, deepcopy(getattr(self, a)))
        return s

    def table(self, obj):
        return getattr(self, TABLES[obj][3])


def load_state(inputs_dir, quarantine):
    st = State()
    for obj, (fname, cols, idc, attr) in TABLES.items():
        rows = read_csv(Path(inputs_dir) / fname, cols, idc, quarantine, numeric=("amount_eur", "employees"))
        setattr(st, attr, {r[idc]: {c: r[c] for c in cols} for r in rows})
    return st


def load_arrivals(inputs_dir, quarantine):
    rows = read_csv(Path(inputs_dir) / "arrivals.csv", ARRIVAL_COLS, None, quarantine)
    out = []
    for i, r in enumerate(rows, start=2):
        try:
            d = date.fromisoformat(r["date"])
            if r["op"] not in ("create", "set") or r["object"] not in OBJECTS:
                raise ValueError(f"bad op or object {r['op']}/{r['object']}")
            p = json.loads(r["payload"])
            if not isinstance(p, dict):
                raise ValueError("payload is not an object")
        except (ValueError, json.JSONDecodeError) as e:
            quarantine.append(("arrivals.csv", i, f"bad arrival: {e}", "|".join(r.values())))
            continue
        out.append({"date": d, "op": r["op"], "object": r["object"], "id": r["id"], "payload": p})
    return out


def load_edits(inputs_dir, quarantine):
    rows = read_csv(Path(inputs_dir) / "owner_edits.csv", EDIT_COLS, "edit_id", quarantine)
    return [dict(r, earliest_day=date.fromisoformat(r["earliest_day"])) for r in rows]


def load_decisions(inputs_dir, quarantine):
    rows = read_csv(Path(inputs_dir) / "admin_decisions.csv", DECISION_COLS, None, quarantine)
    good = []
    for i, r in enumerate(rows, start=2):
        if r["decision"] not in ("confirmed", "rejected") or not r["lag_days"].lstrip("-").isdigit():
            quarantine.append(("admin_decisions.csv", i, "bad decision or lag", "|".join(r.values())))
            continue
        good.append(dict(r, lag_days=int(r["lag_days"])))
    return good


def resolve(state, rec_id):
    """Follow merged-away ids to the survivor, as a CRM does when a merged record is referenced later."""
    seen = 0
    while rec_id in state.merged and seen < 20:
        rec_id = state.merged[rec_id]
        seen += 1
    return rec_id


def apply_arrival(state, ev, log):
    """Apply one arrival. Returns True if applied. A reference to a merged-away account or contact is redirected to the survivor.
    A set on an unknown id is logged and skipped."""
    obj, p = ev["object"], dict(ev["payload"])
    tab = state.table(obj)
    for k in ("account_id", "contact_id"):
        if k in p and p[k] in state.merged:
            log.append(f"arrival for {obj} {ev['id']}: {k} {p[k]} was merged, redirected to {resolve(state, p[k])}")
            p[k] = resolve(state, p[k])
    rid = resolve(state, ev["id"]) if ev["op"] == "set" else ev["id"]
    if ev["op"] == "create":
        if rid in tab:
            log.append(f"arrival create skipped, {obj} {rid} already exists")
            return False
        cols = TABLES[obj][1]
        tab[rid] = {c: str(p.get(c, "")) for c in cols}
        tab[rid][TABLES[obj][2]] = rid
        return True
    if rid not in tab:
        log.append(f"arrival set skipped, {obj} {rid} does not exist")
        return False
    for k, v in p.items():
        if k in tab[rid]:
            tab[rid][k] = str(v)
    return True
