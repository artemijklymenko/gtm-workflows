"""Generate the inputs and the answer key. Own seed. The pipeline never imports this module's output from answer/."""
import random
from datetime import date

from . import spec
from .config import add_months, find_repo_root, months_of_window, read_csv_rows, to_date, write_csv

NEW_SEAT_DATE = date(2026, 11, 12)

USER_HEADER = ["user_id", "label", "team", "kind", "status", "left_date"]
TOOL_HEADER = ["tool_id", "name", "category", "owner_team", "purpose", "crm_link", "stores_personal_data", "creates_records", "admin_user"]
CONTRACT_HEADER = ["contract_id", "tool_id", "seats_bought", "price_model", "unit_price_eur", "billing_frequency", "term_months",
                   "start_date", "renewal_date", "notice_days", "auto_renew", "uplift_pct", "seat_floor_pct"]
SEAT_HEADER = ["tool_id", "user_id", "seat_type", "assigned_date"]
USAGE_HEADER = ["month", "tool_id", "user_id", "logins", "key_actions"]
CAP_HEADER = ["tool_id", "capability_id", "level", "usage_share"]
REQ_HEADER = ["request_id", "title", "capability_id", "requested_by_team", "annual_cost_eur", "first_term_months", "pilot_on_own_data",
              "requirements_written", "support_references_checked", "api_access", "crm_mapping"]


def build_users(cfg, repo):
    reps = read_csv_rows(repo / cfg["data_dir"] / "reps.csv", ["rep_id", "name", "role", "start_date"])
    users = []
    for r in reps:
        users.append((r["rep_id"], r["role"], spec.ROLE_TEAM[r["role"]], "person", "active", ""))
    for prefix, label, team, ids in (("M", "Marketing user", "Marketing", spec.MKT), ("S", "Support agent", "Support", spec.SUP),
                                     ("C", "Customer success operations user", "Customer Success", spec.CSO), ("F", "Finance analyst", "Finance", spec.FIN)):
        for i, uid in enumerate(ids, 1):
            users.append((uid, f"{label} {i}", team, "person", "active", ""))
    for uid in sorted(cfg["generator"]["leavers"]):
        label, left = cfg["generator"]["leavers"][uid]
        users.append((uid, label, spec.LEAVER_TEAM[uid], "person", "left", str(left)))
    for i, uid in enumerate(spec.SVC, 1):
        users.append((uid, f"Integration account {i}", "RevOps", "service", "active", ""))
    starts = {r["rep_id"]: to_date(r["start_date"]) for r in reps}
    return users, starts


def expand(plan, rng):
    """Turn a seat plan into (user, behaviour) pairs in a stable order."""
    out = []
    for who, beh in plan:
        users = [who] if isinstance(who, str) else list(who)
        for u in users:
            b = beh
            if isinstance(beh, dict):
                keys = list(beh)
                x, acc, b = rng.random(), 0.0, keys[-1]
                for k in keys:
                    acc += beh[k]
                    if x < acc:
                        b = k
                        break
            out.append((u, b))
    return out


def seat_type(b):
    return {"admin": "admin", "integration": "integration", "idle_integration": "integration"}.get(b, "standard")


def expected_class(b):
    if b in ("heavy", "regular"):
        return "active"
    if b == "light":
        return "active_or_underused"
    if b == "dormant":
        return "unused_never"
    if b.startswith("lapsed"):
        return "unused_lapsed"
    if b == "leaver":
        return "leaver"
    if b in ("admin", "integration", "idle_integration"):
        return "protected"
    if b == "new":
        return "grace"
    if b == "quarterly":
        return "periodic"
    if b.startswith("late"):
        return "active"
    raise ValueError(b)


def month_actions(b, idx, m, left, rng, means):
    """(logins, key_actions) for one seat-month. idx is the month index in the window, 0 = first."""
    def around(mean):
        return max(1, round(mean * (0.7 + 0.6 * rng.random())))
    if b == "heavy":
        return rng.randint(14, 24), around(means["heavy"])
    if b == "regular":
        return rng.randint(7, 14), around(means["regular"])
    if b == "light":
        return rng.randint(1, 4), rng.randint(0, 2 * means["light"])
    if b == "quarterly":
        return (rng.randint(3, 6), around(means["regular"] * 0.7)) if idx % 3 == 0 else (0, 0)
    if b == "dormant":
        return (rng.randint(1, 2) if rng.random() < 0.4 else 0), 0
    if b.startswith("lapsed"):
        k = int(b.split(":")[1])
        return (rng.randint(7, 14), around(means["regular"])) if idx <= k else (0, 0)
    if b.startswith("late"):
        k = int(b.split(":")[1])
        return (rng.randint(7, 14), around(means["regular"])) if idx >= k else (0, 0)
    if b == "leaver":
        if m > left.replace(day=1):
            return 0, 0
        lg, ka = rng.randint(7, 14), around(means["regular"])
        return (lg, ka // 2) if m == left.replace(day=1) else (lg, ka)
    if b == "admin":
        return rng.randint(1, 5), rng.randint(0, 4)
    if b == "integration":
        return 0, rng.randint(400, 900)
    if b == "idle_integration":
        return 0, 0
    if b == "new":
        return 0, 0
    raise ValueError(b)


def generate(cfg, inputs_dir, answer_dir, repo=None):
    repo = repo or find_repo_root()
    rng = random.Random(cfg["seed"])
    months = months_of_window(cfg)
    users, starts = build_users(cfg, repo)
    left_dates = {u[0]: to_date(u[5]) for u in users if u[5]}
    write_csv(inputs_dir / "users.csv", USER_HEADER, users)
    write_csv(inputs_dir / "tools.csv", TOOL_HEADER, [(t[0], t[1], t[2], t[3], t[4], t[5], str(t[6]).lower(), str(t[7]).lower(), t[8]) for t in spec.TOOLS])

    contracts = []
    for i, (tid, c) in enumerate(sorted(spec.CONTRACTS.items()), 1):
        seats, model, price, billing, term, renewal, notice, auto, uplift, floor = c
        ren = to_date(renewal)
        contracts.append((f"K{i:02d}", tid, "" if seats is None else seats, model, price, billing, term, add_months(ren, -term), ren, notice,
                          str(auto).lower(), "" if uplift is None else uplift, "" if floor is None else floor))
    write_csv(inputs_dir / "contracts.csv", CONTRACT_HEADER, contracts)

    seats, usage, behaviours = [], [], []
    for tid in sorted(spec.SEATS):
        seen = set()
        for uid, beh in expand(spec.SEATS[tid], rng):
            assert (tid, uid) not in seen, (tid, uid)
            seen.add((tid, uid))
            if beh == "new":
                assigned = NEW_SEAT_DATE
            else:
                earliest = max(starts.get(uid, date(2024, 1, 1)), date(2024, 1, 1))
                assigned = date.fromordinal(min(earliest.toordinal() + rng.randint(0, 200), date(2025, 10, 31).toordinal()))
            seats.append((tid, uid, seat_type(beh), assigned))
            behaviours.append((tid, uid, beh, expected_class(beh), assigned))
            for idx, m in enumerate(months):
                if assigned.replace(day=1) > m:
                    continue
                lg, ka = month_actions(beh, idx, m, left_dates.get(uid), rng, cfg["generator"]["usage_means"])
                usage.append([m, tid, uid, lg, ka])

    # three planted bad rows so the real run shows the quarantine
    seats_out = list(seats)
    seats_out.append(("T07", "R05", "standard", date(2025, 6, 1)))        # duplicate of an existing seat
    seats_out.append(("T07", "U999", "standard", date(2025, 6, 1)))       # user that does not exist
    bad_usage = next(u for u in usage if u[1] == "T09" and u[2] == "F02" and u[0] == date(2026, 3, 1))
    bad_usage[4] = -5
    write_csv(inputs_dir / "seats.csv", SEAT_HEADER, seats_out)
    write_csv(inputs_dir / "usage_monthly.csv", USAGE_HEADER, usage)
    caps = []
    for tid in sorted(spec.CAPS):
        for cap in spec.CAPABILITIES:
            if cap in spec.CAPS[tid]:
                lvl, share = spec.CAPS[tid][cap]
                caps.append((tid, cap, lvl, f"{share:.2f}"))
    write_csv(inputs_dir / "capabilities.csv", CAP_HEADER, caps)
    write_csv(inputs_dir / "tool_requests.csv", REQ_HEADER, spec.REQUESTS)

    write_answer(cfg, answer_dir, behaviours, users, bad_usage)
    return {"seats": len(seats_out), "usage": len(usage), "users": len(users)}


def write_answer(cfg, answer_dir, behaviours, users, bad_usage):
    write_csv(answer_dir / "seat_behaviour.csv", ["tool_id", "user_id", "behaviour", "expected_class", "assigned_date"], behaviours)
    planted = []
    for tid, uid, beh, cls, _ in behaviours:
        if cls == "unused_never":
            planted.append(("seat_never_used", tid, uid, "no key action in the whole window"))
        elif cls == "unused_lapsed":
            planted.append(("seat_lapsed", tid, uid, f"used until month index {beh.split(':')[1]}, none in the last two months"))
        elif cls == "periodic":
            planted.append(("periodic_user_not_unused", tid, uid, "uses the tool once a quarter (Dec, Mar, Jun, Sep): no key action in the last two months, but the seat is needed"))
        elif cls == "leaver":
            planted.append(("seat_of_leaver", tid, uid, "user left before the as-of date"))
        elif cls == "grace":
            planted.append(("seat_in_grace_not_unused", tid, uid, "assigned 2026-11-12, must not be called unused"))
        elif beh == "idle_integration":
            planted.append(("integration_seat_idle_not_unused", tid, uid, "service account with no actions, must be listed for the owner, not as unused"))
        elif beh == "admin":
            planted.append(("admin_seat_not_unused", tid, uid, "admin seat, never called unused"))
    planted += [
        ("overlap_pair", "T03", "T04", "keep T03, retire T04: T04 cover by T03 is 1.00 and T04 has far fewer active users"),
        ("overlap_pair", "T06", "T15", "keep T15, retire T06: e-signature is fully covered by contract storage, usage similar"),
        ("overlap_decoy_not_flagged", "T05", "T11", "conversation recording against the dialler sits just under the 0.70 threshold"),
        ("overlap_plain_only", "T13", "T12", "webinar platform lists capabilities the marketing tool holds but uses them for 15 percent of its actions"),
        ("renewal_missed", "T08", "", "renews 2027-01-09 with 60 days notice: deadline 2026-11-10 has passed"),
        ("renewal_act_now", "T05", "", "renews 2027-01-24 with 30 days notice: deadline 2026-12-25, act-by 2026-11-25"),
        ("personal_data_no_crm_link", "T19", "", "stores prospect viewer data, CRM link none"),
        ("personal_data_reads_only", "T13", "", "registrant records, reads the CRM but does not write back"),
        ("personal_data_reads_only", "T14", "", "health notes on customers, reads the CRM but does not write back"),
        ("crm_writer_no_owner", "T17", "", "writes to the CRM, no owner team"),
        ("no_administrator", "T16", "", "no administrator"),
        ("no_administrator", "T20", "", "no administrator"),
        ("no_administrator", "T21", "", "no administrator"),
        ("administrator_left", "T13", "", "administrator X03 left on 2026-07-31"),
        ("leave_alone", "T02", "", "heavily used and the dearest tool after the CRM: no retire or replace item"),
        ("uplift_clause", "T03", "", "20 percent uplift at renewal"),
        ("replace_candidate", "T14", "", "best cover by the CRM sits between 0.50 and 0.70 at a cost above EUR 10,000"),
        ("quarantine_duplicate_seat", "T07", "R05", "second row for the same seat"),
        ("quarantine_unknown_user", "T07", "U999", "seat for a user that does not exist"),
        ("quarantine_negative_usage", "T09", "F02", "key actions -5 in 2026-03"),
    ]
    write_csv(answer_dir / "planted.csv", ["kind", "tool_id", "other", "detail"], planted)
