"""Load and check the inputs. A bad row goes to quarantine with a reason. A missing or unreadable file stops the run with one line."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .config import AuditError, add_months, dec, find_repo_root, months_of_window, read_csv_rows, to_date

CRM_LINKS = ("writes", "reads", "both", "none", "self")
SEAT_TYPES = ("standard", "admin", "integration")
PRICE_MODELS = ("per_seat_month", "flat_year")
BILLING = ("monthly", "quarterly", "annual")


class Data:
    def __init__(self):
        self.tools = {}
        self.contracts = {}
        self.users = {}
        self.seats = []
        self.usage = {}          # (tool, user) -> {month date: (logins, key_actions)}
        self.caps = {}           # tool -> {capability: (level, share)}
        self.requests = []
        self.quarantine = []     # (file, line, reason, content)
        self.warnings = []
        self.no_contract = []    # tool ids without a valid contract
        self.excluded_from_overlap = []
        self.missing_usage_months = 0

    def q(self, file, row, reason):
        content = ";".join(f"{k}={v}" for k, v in row.items() if k != "_line")
        self.quarantine.append((file, row.get("_line", ""), reason, content))


def _bool(v, field):
    s = str(v).strip().lower()
    if s not in ("true", "false"):
        raise ValueError(f"{field} must be true or false, got '{v}'")
    return s == "true"


def _int(v, field, lo=0, hi=None, blank_ok=False):
    s = str(v).strip()
    if s == "" and blank_ok:
        return None
    try:
        n = int(s)
    except ValueError:
        raise ValueError(f"{field} is not a whole number: '{v}'")
    if n < lo or (hi is not None and n > hi):
        raise ValueError(f"{field} out of range: {n}")
    return n


def _date(v, field):
    try:
        return date.fromisoformat(str(v).strip())
    except ValueError:
        raise ValueError(f"{field} is not a date YYYY-MM-DD: '{v}'")


def load_all(inputs_dir, cfg, repo=None):
    repo = repo or find_repo_root()
    d = Data()
    _load_users(d, inputs_dir, cfg, repo)
    _load_tools(d, inputs_dir)
    _load_contracts(d, inputs_dir, cfg)
    _load_seats(d, inputs_dir)
    _load_usage(d, inputs_dir, cfg)
    _load_caps(d, inputs_dir)
    _load_requests(d, inputs_dir)
    return d


def _load_users(d, inputs_dir, cfg, repo):
    rep_ids = {r["rep_id"] for r in read_csv_rows(repo / cfg["data_dir"] / "reps.csv", ["rep_id"])}
    for r in read_csv_rows(inputs_dir / "users.csv", ["user_id", "label", "team", "kind", "status", "left_date"]):
        uid = r["user_id"].strip()
        try:
            if not uid:
                raise ValueError("user_id is blank")
            if uid in d.users:
                raise ValueError("duplicate user_id")
            if re.fullmatch(r"R\d\d", uid) and uid not in rep_ids:
                raise ValueError("rep id not in reps.csv")
            if r["status"] not in ("active", "left"):
                raise ValueError(f"status must be active or left, got '{r['status']}'")
            if r["kind"] not in ("person", "service"):
                raise ValueError(f"kind must be person or service, got '{r['kind']}'")
            left = None
            if r["status"] == "left":
                left = _date(r["left_date"], "left_date")
            d.users[uid] = {"user_id": uid, "label": r["label"], "team": r["team"], "kind": r["kind"], "status": r["status"], "left_date": left}
        except ValueError as e:
            d.q("users.csv", r, str(e))


def _load_tools(d, inputs_dir):
    cols = ["tool_id", "name", "category", "owner_team", "purpose", "crm_link", "stores_personal_data", "creates_records", "admin_user"]
    for r in read_csv_rows(inputs_dir / "tools.csv", cols):
        try:
            tid = r["tool_id"].strip()
            if not tid or tid in d.tools:
                raise ValueError("blank or duplicate tool_id")
            if r["crm_link"] not in CRM_LINKS:
                raise ValueError(f"crm_link must be one of {', '.join(CRM_LINKS)}, got '{r['crm_link']}'")
            d.tools[tid] = {"tool_id": tid, "name": r["name"], "category": r["category"], "owner_team": r["owner_team"].strip(), "purpose": r["purpose"],
                            "crm_link": r["crm_link"], "personal": _bool(r["stores_personal_data"], "stores_personal_data"),
                            "creates_records": _bool(r["creates_records"], "creates_records"), "admin_user": r["admin_user"].strip()}
        except ValueError as e:
            d.q("tools.csv", r, str(e))


def _load_contracts(d, inputs_dir, cfg):
    cols = ["contract_id", "tool_id", "seats_bought", "price_model", "unit_price_eur", "billing_frequency", "term_months", "start_date",
            "renewal_date", "notice_days", "auto_renew", "uplift_pct", "seat_floor_pct"]
    for r in read_csv_rows(inputs_dir / "contracts.csv", cols):
        try:
            tid = r["tool_id"].strip()
            if tid not in d.tools:
                raise ValueError("tool_id not in tools.csv")
            if tid in d.contracts:
                raise ValueError("second contract for the same tool")
            if r["price_model"] not in PRICE_MODELS:
                raise ValueError(f"price_model must be one of {', '.join(PRICE_MODELS)}")
            if r["billing_frequency"] not in BILLING:
                raise ValueError(f"billing_frequency must be one of {', '.join(BILLING)}")
            try:
                price = dec(r["unit_price_eur"])
            except InvalidOperation:
                raise ValueError(f"unit_price_eur is not a number: '{r['unit_price_eur']}'")
            if price <= 0:
                raise ValueError("unit_price_eur must be above zero")
            per_seat = r["price_model"] == "per_seat_month"
            lim = cfg["limits"]
            top = lim["max_seat_price_eur_month"] if per_seat else lim["max_flat_fee_eur_year"]
            if price > top:
                raise ValueError(f"unit_price_eur {price} is above the limit of {top} for a {'per-seat' if per_seat else 'flat-fee'} contract")
            seats = _int(r["seats_bought"], "seats_bought", lo=1, hi=lim["max_seats"], blank_ok=not per_seat)
            if per_seat and seats is None:
                raise ValueError("a per-seat contract needs seats_bought")
            term = _int(r["term_months"], "term_months", lo=1)
            start, ren = _date(r["start_date"], "start_date"), _date(r["renewal_date"], "renewal_date")
            if add_months(start, term) != ren:
                raise ValueError("renewal_date is not start_date plus term_months")
            if ren < cfg["as_of"]:
                raise ValueError("renewal_date is before the as-of date: contract data is stale")
            uplift = _int(r["uplift_pct"], "uplift_pct", lo=0, hi=100, blank_ok=True) or 0
            floor = _int(r["seat_floor_pct"], "seat_floor_pct", lo=0, hi=100, blank_ok=True)
            d.contracts[tid] = {"contract_id": r["contract_id"], "tool_id": tid, "seats_bought": seats, "price_model": r["price_model"], "unit_price": price,
                                "billing": r["billing_frequency"], "term_months": term, "start": start, "renewal": ren,
                                "notice_days": _int(r["notice_days"], "notice_days", lo=0, hi=cfg["limits"]["max_notice_days"]), "auto_renew": _bool(r["auto_renew"], "auto_renew"),
                                "uplift_pct": uplift, "floor_pct": floor}
        except ValueError as e:
            d.q("contracts.csv", r, str(e))
    d.no_contract = sorted(t for t in d.tools if t not in d.contracts)
    for t in d.no_contract:
        d.warnings.append(f"Tool {t} has no valid contract and is not costed")


def _load_seats(d, inputs_dir):
    seen = set()
    for r in read_csv_rows(inputs_dir / "seats.csv", ["tool_id", "user_id", "seat_type", "assigned_date"]):
        try:
            tid, uid = r["tool_id"].strip(), r["user_id"].strip()
            if tid not in d.tools:
                raise ValueError("tool_id not in tools.csv")
            if uid not in d.users:
                raise ValueError("user_id not in users.csv")
            if r["seat_type"] not in SEAT_TYPES:
                raise ValueError(f"seat_type must be one of {', '.join(SEAT_TYPES)}")
            if (tid, uid) in seen:
                raise ValueError("duplicate seat: the first row for this tool and user is kept")
            assigned = _date(r["assigned_date"], "assigned_date")
            seen.add((tid, uid))
            d.seats.append({"tool_id": tid, "user_id": uid, "seat_type": r["seat_type"], "assigned": assigned})
        except ValueError as e:
            d.q("seats.csv", r, str(e))


def _load_usage(d, inputs_dir, cfg):
    seat_keys = {(s["tool_id"], s["user_id"]) for s in d.seats}
    months = set(months_of_window(cfg))
    for r in read_csv_rows(inputs_dir / "usage_monthly.csv", ["month", "tool_id", "user_id", "logins", "key_actions"]):
        try:
            key = (r["tool_id"].strip(), r["user_id"].strip())
            if key not in seat_keys:
                raise ValueError("no seat for this tool and user")
            m = _date(r["month"], "month")
            if m not in months:
                raise ValueError("month is not the first day of a month inside the window")
            logins, ka = _int(r["logins"], "logins"), _int(r["key_actions"], "key_actions")
            slot = d.usage.setdefault(key, {})
            if m in slot:
                raise ValueError("duplicate usage row for this seat and month")
            slot[m] = (logins, ka)
        except ValueError as e:
            d.q("usage_monthly.csv", r, str(e))
    usage_seen = {k: set(v) for k, v in d.usage.items()}
    # a seat-month with no row counts as zero actions
    for s in d.seats:
        slot = d.usage.setdefault((s["tool_id"], s["user_id"]), {})
        for m in sorted(months):
            if m >= s["assigned"].replace(day=1) and m not in slot:
                d.missing_usage_months += 1
                slot[m] = (0, 0)
    for m in months_of_window(cfg)[-cfg["usage"]["active_months"]:]:
        due = [s for s in d.seats if s["assigned"].replace(day=1) <= m]
        gone = sum(1 for s in due if m not in usage_seen.get((s["tool_id"], s["user_id"]), set()))
        if due and gone / len(due) > cfg["usage"]["max_missing_share"]:
            raise AuditError(f"usage_monthly.csv has no row for {gone} of {len(due)} seats in {m:%Y-%m}: the export looks cut off, and every seat would look unused")
    if d.missing_usage_months:
        n = d.missing_usage_months
        d.warnings.append(f"{n} seat-month{'s' if n != 1 else ''} had no usage row and {'were' if n != 1 else 'was'} counted as zero actions")


def _load_caps(d, inputs_dir):
    bad = set()
    rows = {}
    for r in read_csv_rows(inputs_dir / "capabilities.csv", ["tool_id", "capability_id", "level", "usage_share"]):
        try:
            tid, cap = r["tool_id"].strip(), r["capability_id"].strip()
            if tid not in d.tools:
                raise ValueError("tool_id not in tools.csv")
            if not cap:
                raise ValueError("capability_id is blank")
            level = _int(r["level"], "level", lo=1, hi=2)
            try:
                share = float(r["usage_share"])
            except ValueError:
                raise ValueError(f"usage_share is not a number: '{r['usage_share']}'")
            if not 0 <= share <= 1:
                raise ValueError("usage_share must be between 0 and 1")
            if cap in rows.setdefault(tid, {}):
                raise ValueError("duplicate capability for this tool")
            rows[tid][cap] = (level, share)
        except ValueError as e:
            d.q("capabilities.csv", r, str(e))
            if r.get("tool_id", "").strip() in d.tools:
                bad.add(r["tool_id"].strip())
    for tid in sorted(d.tools):
        caps = rows.get(tid)
        if tid in bad or not caps:
            d.excluded_from_overlap.append((tid, "capability rows were rejected" if tid in bad else "no capability rows"))
            continue
        total = sum(v[1] for v in caps.values())
        if abs(total - 1.0) > 0.011:
            d.excluded_from_overlap.append((tid, f"usage shares add to {total:.2f}, not 1"))
            continue
        d.caps[tid] = caps
    for tid, why in d.excluded_from_overlap:
        d.warnings.append(f"Tool {tid} is left out of the overlap analysis: {why}")


def _load_requests(d, inputs_dir):
    cols = ["request_id", "title", "capability_id", "requested_by_team", "annual_cost_eur", "first_term_months", "pilot_on_own_data",
            "requirements_written", "support_references_checked", "api_access", "crm_mapping"]
    for r in read_csv_rows(inputs_dir / "tool_requests.csv", cols):
        try:
            for f, ok in (("pilot_on_own_data", ("yes", "planned", "no")), ("requirements_written", ("yes", "partial", "no")),
                          ("api_access", ("open", "limited", "none")), ("crm_mapping", ("all", "some", "none"))):
                if r[f] not in ok:
                    raise ValueError(f"{f} must be one of {', '.join(ok)}, got '{r[f]}'")
            d.requests.append({"request_id": r["request_id"], "title": r["title"], "capability": r["capability_id"].strip(), "team": r["requested_by_team"],
                               "cost": dec(r["annual_cost_eur"]), "term": _int(r["first_term_months"], "first_term_months", lo=1),
                               "pilot": r["pilot_on_own_data"], "requirements": r["requirements_written"],
                               "references": _int(r["support_references_checked"], "support_references_checked", lo=0),
                               "api": r["api_access"], "mapping": r["crm_mapping"]})
        except (ValueError, InvalidOperation) as e:
            d.q("tool_requests.csv", r, str(e))
