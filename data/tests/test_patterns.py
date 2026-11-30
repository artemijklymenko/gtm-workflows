"""Pattern tests: each planted pattern must be findable again from the CSV files alone.

The true parameters are in data/PLANTED_PATTERNS.md and data/generator_config.yaml.
The thresholds here are looser than the planted values on purpose, so normal noise does not fail them.
"""

from collections import defaultdict
from datetime import timedelta

from helpers import (by_key, closed_in_window_deals, company, config, d, dt, history_by_deal, median, rate,
                     table, window)

START, END = window()
NEW_STAGES = [s["name"] for s in company()["stages"]]
OPEN_STAGES = NEW_STAGES[:-2]
WON = "Closed Won"
STALL_RATIO = 5
OVER_COMMITTER = "R10"
SANDBAGGER = "R07"


def is_won(deal):
    return deal["outcome"] == "won"


def snapshots_by_deal():
    grouped = defaultdict(list)
    for row in table("deal_snapshots_weekly"):
        grouped[row["deal_id"]].append(row)
    for rows in grouped.values():
        rows.sort(key=lambda r: r["snapshot_date"])
    return grouped


def observed_pushes():
    """For each deal, the pushes visible in weekly snapshots: (old expected date, new expected date)."""
    result = {}
    for deal_id, rows in snapshots_by_deal().items():
        events = []
        for before, after in zip(rows, rows[1:]):
            old, new = d(before["expected_close_date"]), d(after["expected_close_date"])
            if (new - old).days >= 7:
                events.append((old, new))
        result[deal_id] = events
    return result


def days_to_quarter_end(day):
    quarter_last_month = ((day.month - 1) // 3 + 1) * 3
    last = d(f"{day.year}-{quarter_last_month:02d}-01")
    end = (last.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return (end - day).days


# ---------- slippage ----------

def test_a_meaningful_share_of_deals_slip():
    pushes = observed_pushes()
    candidates = [x for x in closed_in_window_deals() if x["deal_id"] in pushes]
    pushed = [x for x in candidates if pushes[x["deal_id"]]]
    assert len(candidates) > 200
    assert 0.20 <= len(pushed) / len(candidates) <= 0.60


def test_pushes_cluster_at_quarter_ends():
    window_days = config()["slippage"]["qe_window_days"]
    events = [e for evs in observed_pushes().values() for e in evs]
    assert len(events) > 100
    share = sum(days_to_quarter_end(old) <= window_days for old, _ in events) / len(events)
    calendar_share = (window_days + 1) / 91
    assert share > calendar_share + 0.15, (share, calendar_share)


def test_pushed_deals_win_less_often():
    pushes = observed_pushes()
    deals = [x for x in closed_in_window_deals() if x["deal_id"] in pushes]
    pushed = [x for x in deals if pushes[x["deal_id"]]]
    clean = [x for x in deals if not pushes[x["deal_id"]]]
    assert rate(pushed, is_won) < rate(clean, is_won) - 0.05, (rate(pushed, is_won), rate(clean, is_won))


# ---------- rep forecast behaviour ----------

def ever_commit_deals():
    """deal_id -> True for every deal that sat in Commit at any weekly snapshot."""
    return {r["deal_id"] for r in table("deal_snapshots_weekly") if r["forecast_category"] == "Commit"}


def commit_accuracy(owner_filter):
    committed = ever_commit_deals()
    deals = [x for x in table("deals") if x["deal_id"] in committed and x["outcome"] != "open"
             and x["cohort"] != "legacy_customer" and owner_filter(x["owner_ae_id"])]
    return rate(deals, is_won), len(deals)


def test_over_committer_has_lower_commit_accuracy():
    own, n_own = commit_accuracy(lambda ae: ae == OVER_COMMITTER)
    others, n_others = commit_accuracy(lambda ae: ae != OVER_COMMITTER)
    assert n_own >= 15 and n_others >= 40
    assert own < others - 0.15, (own, others)


def test_over_committer_commits_more_late_stage_deals():
    shares = {}
    for ae in ("R10", "R04", "R05", "R06", "R08", "R09", "R11"):
        rows = [r for r in table("deal_snapshots_weekly") if r["stage"] == "Negotiation"]
        owners = by_key(table("deals"), "deal_id")
        mine = [r for r in rows if owners[r["deal_id"]]["owner_ae_id"] == ae]
        shares[ae] = sum(r["forecast_category"] == "Commit" for r in mine) / len(mine)
    others = [v for k, v in shares.items() if k != OVER_COMMITTER]
    assert shares[OVER_COMMITTER] > max(others)


def test_sandbagger_wins_come_from_best_case_or_pipeline():
    committed = ever_commit_deals()

    def never_committed_share(owner_filter):
        won = [x for x in table("deals") if is_won(x) and d(x["close_date"]) >= START
               and owner_filter(x["owner_ae_id"])]
        return sum(x["deal_id"] not in committed for x in won) / len(won), len(won)

    own, n_own = never_committed_share(lambda ae: ae == SANDBAGGER)
    others, _ = never_committed_share(lambda ae: ae != SANDBAGGER)
    assert n_own >= 8
    assert own > 0.75 and own > others + 0.25, (own, others)


# ---------- stalled deals ----------

def stage_durations():
    """(deal_id, stage, days spent) for every stage a deal has left."""
    result = []
    for deal_id, rows in history_by_deal().items():
        for before, after in zip(rows, rows[1:]):
            if before["to_stage"] in OPEN_STAGES:
                result.append((deal_id, before["to_stage"], (dt(after["changed_at"]) - dt(before["changed_at"])).days))
    return result


def usual_days(deal, stage):
    """The usual time in a stage for this size band and source, from the public stage medians."""
    timing = config()["stage_timing"]
    band = by_key(table("segments"), "segment_id")[deal["segment_id"]]["size_band"]
    return timing["median_days"][stage] * timing["size_band_factor"][band] * timing["source_factor"][deal["source"]]


def test_some_open_deals_sit_far_too_long_and_such_deals_rarely_close():
    """A stage that took more than five times its usual time marks a stalled deal."""
    deals = by_key(table("deals"), "deal_id")
    stalled_ids = {deal_id for deal_id, stage, days in stage_durations()
                   if days > STALL_RATIO * usual_days(deals[deal_id], stage)}
    closed = closed_in_window_deals()
    stalled = [x for x in closed if x["deal_id"] in stalled_ids]
    normal = [x for x in closed if x["deal_id"] not in stalled_ids]
    assert len(stalled) >= 8
    assert rate(stalled, is_won) < 0.6 * rate(normal, is_won), (rate(stalled, is_won), rate(normal, is_won))

    history = history_by_deal()
    open_long = 0
    for x in deals.values():
        if x["outcome"] == "open":
            last = history[x["deal_id"]][-1]
            age = (dt(f"{END}T23:59:59") - dt(last["changed_at"])).days
            if age > STALL_RATIO * usual_days(x, last["to_stage"]):
                open_long += 1
    assert open_long >= 10


# ---------- rep x segment fit ----------

STRONG_PAIRS = [("R04", "LOG_MM"), ("R05", "FS_MM"), ("R06", "FS_SMB"), ("R07", "RET_MM"), ("R08", "FS_MM"),
                ("R09", "LOG_ENT")]
WEAK_PAIRS = [("R05", "LOG_ENT"), ("R06", "FS_MM"), ("R08", "LOG_MM"), ("R11", "RET_MM"), ("R07", "FS_SMB")]


def pair_deals(pairs):
    return [x for x in closed_in_window_deals() if (x["owner_ae_id"], x["segment_id"]) in pairs]


def test_strong_pairs_win_more_than_weak_pairs():
    strong, weak = pair_deals(STRONG_PAIRS), pair_deals(WEAK_PAIRS)
    assert len(strong) >= 60 and len(weak) >= 40
    assert rate(strong, is_won) > rate(weak, is_won) + 0.10, (rate(strong, is_won), rate(weak, is_won))


def test_strong_pairs_move_through_stages_faster_than_weak_pairs():
    """Days spent in each finished stage, as a share of the usual time for that stage, size band and source."""
    timing = config()["stage_timing"]
    segments = by_key(table("segments"), "segment_id")
    deals = by_key(table("deals"), "deal_id")
    ratios = {"strong": [], "weak": []}
    for deal_id, rows in history_by_deal().items():
        deal = deals[deal_id]
        pair = (deal["owner_ae_id"], deal["segment_id"])
        group = "strong" if pair in STRONG_PAIRS else "weak" if pair in WEAK_PAIRS else None
        if group is None or deal["cohort"] != "in_window" or deal["source"] == "expansion":
            continue
        usual = timing["size_band_factor"][segments[deal["segment_id"]]["size_band"]] * timing["source_factor"][deal["source"]]
        for before, after in zip(rows, rows[1:]):
            if before["to_stage"] in OPEN_STAGES and after["to_stage"] in OPEN_STAGES:
                spent = (dt(after["changed_at"]) - dt(before["changed_at"])).days
                ratios[group].append(spent / (timing["median_days"][before["to_stage"]] * usual))
    assert len(ratios["strong"]) > 100 and len(ratios["weak"]) > 50
    assert median(ratios["strong"]) < 0.85 * median(ratios["weak"])


def test_the_best_rep_for_a_segment_is_not_always_the_one_assigned():
    """Three segments each have a covering AE who clearly beats a covering colleague."""
    deals = closed_in_window_deals()
    comparisons = [("LOG_ENT", "R09", "R05"), ("FS_MM", "R08", "R06"), ("LOG_MM", "R04", "R08")]
    better_rows, worse_rows, holds = [], [], 0
    for seg, better, worse in comparisons:
        b = [x for x in deals if x["owner_ae_id"] == better and x["segment_id"] == seg]
        w = [x for x in deals if x["owner_ae_id"] == worse and x["segment_id"] == seg]
        better_rows += b
        worse_rows += w
        holds += len(b) >= 5 and len(w) >= 5 and rate(b, is_won) > rate(w, is_won) + 0.05
    assert holds >= 2
    assert rate(better_rows, is_won) > rate(worse_rows, is_won) + 0.05


def test_one_ae_is_much_stronger_in_one_segment_than_another():
    """R05 (Field Services MM vs Logistics Enterprise) and R06 (Field Services SMB vs MM), pooled."""
    deals = closed_in_window_deals()
    good = [x for x in deals if (x["owner_ae_id"], x["segment_id"]) in {("R05", "FS_MM"), ("R06", "FS_SMB")}]
    bad = [x for x in deals if (x["owner_ae_id"], x["segment_id"]) in {("R05", "LOG_ENT"), ("R06", "FS_MM")}]
    assert len(good) >= 25 and len(bad) >= 15
    assert rate(good, is_won) > rate(bad, is_won) + 0.10, (rate(good, is_won), rate(bad, is_won))


def test_some_deals_are_handled_by_an_ae_who_does_not_cover_the_segment():
    """About a tenth of deals go to an AE outside the assignment. Too few to compare win rates by pair."""
    covers = {r["rep_id"]: set(r["segments_covered"].split(";")) for r in table("reps")}
    deals = [x for x in table("deals") if x["cohort"] == "in_window" and x["source"] != "expansion"]
    overflow = [x for x in deals if x["segment_id"] not in covers[x["owner_ae_id"]]]
    share = len(overflow) / len(deals)
    assert 0.06 <= share <= 0.15, share
    assert len({(x["owner_ae_id"], x["segment_id"]) for x in overflow}) >= 5


# ---------- weak segment ----------

def test_healthcare_mid_market_is_the_weak_segment():
    deals = [x for x in table("deals") if x["source"] != "expansion" and x["cohort"] == "in_window"]
    created_share = sum(x["segment_id"] == "HC_MM" for x in deals) / len(deals)
    assert created_share < 0.11, created_share       # an equal share would be 16.7 percent
    closed = closed_in_window_deals()
    hc = [x for x in closed if x["segment_id"] == "HC_MM"]
    rest = [x for x in closed if x["segment_id"] != "HC_MM"]
    assert len(hc) >= 20 and rate(hc, is_won) < 0.5 * rate(rest, is_won), (rate(hc, is_won), rate(rest, is_won))
    covering = sum("HC_MM" in r["segments_covered"] for r in table("reps"))
    assert covering >= 3          # three AEs spend time on a segment with little pipeline


# ---------- source effects ----------

def test_inbound_converts_better_than_outbound():
    deals = closed_in_window_deals()
    inbound = [x for x in deals if x["source"] == "inbound"]
    outbound = [x for x in deals if x["source"] == "outbound_sdr"]
    assert rate(inbound, is_won) > rate(outbound, is_won) + 0.05
    history = history_by_deal()

    def reached_qualified(rows):
        return rate(rows, lambda x: any(h["to_stage"] == "Qualified" for h in history[x["deal_id"]]))

    assert reached_qualified(inbound) > reached_qualified(outbound) + 0.08


def test_partner_deals_are_larger_and_slower():
    deals = [x for x in table("deals") if x["cohort"] == "in_window" and x["source"] != "expansion"]
    amounts = {src: median([float(x["amount_eur"]) for x in deals if x["source"] == src])
               for src in ("inbound", "partner", "outbound_sdr")}
    assert amounts["partner"] > 1.15 * amounts["inbound"], amounts

    source_of = by_key(table("deals"), "deal_id")
    spent = defaultdict(list)
    for deal_id, stage, days in stage_durations():
        deal = source_of[deal_id]
        if deal["cohort"] == "in_window" and deal["segment_id"] and deal["source"] != "expansion":
            spent[deal["source"]].append(days / config()["stage_timing"]["median_days"][stage])
    assert median(spent["partner"]) > 1.2 * median(spent["inbound"])


# ---------- customer health ----------

def health_by_customer():
    grouped = defaultdict(list)
    for row in table("customer_health_inputs_monthly"):
        grouped[row["customer_id"]].append(row)
    for rows in grouped.values():
        rows.sort(key=lambda r: r["month"])
    return grouped


def usage(row):
    return int(row["active_seats"]) / int(row["seats_purchased"])


def usage_drop(rows):
    """Best three months of usage minus the last two months. Needs five months of rows."""
    if len(rows) < 5:
        return None
    best = sorted((usage(r) for r in rows), reverse=True)[:3]
    last2 = [usage(r) for r in rows[-2:]]
    return sum(best) / 3 - sum(last2) / 2


def last3_mean(rows, column):
    return sum(float(r[column]) for r in rows[-3:]) / len(rows[-3:])


def ticket_spike(rows):
    """Tickets in the last three months, against the customer's own earlier months (at least one a month)."""
    earlier = sum(int(r["tickets_opened"]) for r in rows[:-3]) / max(1, len(rows[:-3]))
    return last3_mean(rows, "tickets_opened") / max(earlier, 1.0)


def rows_up_to_event(customer, rows):
    """Health rows up to and including the month of a churn or downgrade."""
    if not customer["churn_or_downgrade_date"]:
        return rows
    return [r for r in rows if d(r["month"]) <= d(customer["churn_or_downgrade_date"])]


def test_usage_late_payment_and_tickets_move_before_churn_or_downgrade():
    """Customers that churned or downgraded vs customers that renewed in the window."""
    health = health_by_customer()
    customers = table("customers")
    left = [c for c in customers if c["status"] in ("churned", "downgraded")]
    left = [c for c in left if len(rows_up_to_event(c, health[c["customer_id"]])) >= 5]
    renewed = [c for c in customers if c["status"] == "active" and d(c["contract_start_date"]) < START
               and int(c["contract_term_months"]) == 12 and d(c["renewal_date"]) > END
               and (d(c["renewal_date"]) - timedelta(days=365)) >= START]
    assert len(left) >= 4 and len(renewed) >= 8, (len(left), len(renewed))

    def average(group, fn):
        values = [fn(rows_up_to_event(c, health[c["customer_id"]])) for c in group]
        values = [v for v in values if v is not None]
        return sum(values) / len(values)

    assert average(left, usage_drop) > average(renewed, usage_drop) + 0.08
    assert average(left, lambda rows: last3_mean(rows, "invoice_days_late_90d")) > \
        2 * average(renewed, lambda rows: last3_mean(rows, "invoice_days_late_90d"))
    assert average(left, ticket_spike) > 1.8 * average(renewed, ticket_spike)


def test_a_few_high_arr_customers_are_quietly_at_risk():
    """Active, top-quarter ARR, usage falling, but no ticket spike and no late payment."""
    health = health_by_customer()
    customers = [c for c in table("customers") if c["status"] == "active"]
    arr = sorted(int(c["arr_current_eur"]) for c in customers)
    top_quarter = arr[int(0.75 * len(arr))]
    quiet = []
    for c in customers:
        rows = health[c["customer_id"]]
        drop = usage_drop(rows)
        if int(c["arr_current_eur"]) < top_quarter or drop is None or drop <= 0.12:
            continue
        if ticket_spike(rows) <= 1.6 and last3_mean(rows, "invoice_days_late_90d") <= 10:
            quiet.append(c)
    assert 3 <= len(quiet) <= 15, len(quiet)


# ---------- solution demand ----------

def requests_by_solution():
    grouped = defaultdict(list)
    for r in table("solution_requests"):
        grouped[r["solution"]].append(r)
    return grouped


def at_risk_customer_ids():
    """Churned, downgraded, or usage falling by more than ten points."""
    health = health_by_customer()
    ids = set()
    for c in table("customers"):
        drop = usage_drop(health[c["customer_id"]])
        if c["status"] != "active" or (drop is not None and drop > 0.10):
            ids.add(c["customer_id"])
    return ids


def test_some_solutions_are_wanted_by_many_customers_and_some_by_one_or_two():
    arr = {c["customer_id"]: int(c["arr_booked_eur"]) for c in table("customers")}
    grouped = requests_by_solution()
    customers_per_solution = {s: {r["customer_id"] for r in rows} for s, rows in grouped.items()}
    sizes = sorted(len(customers_per_solution.get(s["name"], ())) for s in table("solutions"))
    assert sizes[-1] >= 20 and sizes[-3] >= 15
    assert sum(1 for n in sizes if n <= 4) >= 3 and sizes[0] >= 1
    combined = sorted((sum(arr[c] for c in customers_per_solution.get(s["name"], ())) for s in table("solutions")),
                      reverse=True)
    assert sum(combined[:3]) >= 0.30 * sum(combined)        # three solutions carry a large share of the ARR asking
    assert sum(combined[-4:]) <= 0.08 * sum(combined)       # four carry almost none


def test_one_solution_is_wanted_mostly_by_at_risk_customers():
    at_risk = at_risk_customer_ids()
    grouped = requests_by_solution()
    overall = sum(r["customer_id"] in at_risk for rows in grouped.values() for r in rows) / len(table("solution_requests"))
    offline = grouped["Offline mobile mode"]
    share = sum(r["customer_id"] in at_risk for r in offline) / len(offline)
    assert len(offline) >= 10
    assert share > 0.5 and share > overall + 0.2, (share, overall)
    others = [sum(r["customer_id"] in at_risk for r in rows) / len(rows)
              for s, rows in grouped.items() if s != "Offline mobile mode" and len(rows) >= 10]
    assert share > max(others)


def test_one_solution_is_cheap_to_build_but_low_value():
    rows = requests_by_solution()["Custom branding themes"]
    assert len(rows) >= 8
    assert all(r["effort"] == "1" for r in rows)
    all_rows = table("solution_requests")
    mean_value = sum(int(r["value_to_us"]) for r in rows) / len(rows)
    overall = sum(int(r["value_to_us"]) for r in all_rows) / len(all_rows)
    assert mean_value <= 2.0 and overall - mean_value >= 1.0, (mean_value, overall)
