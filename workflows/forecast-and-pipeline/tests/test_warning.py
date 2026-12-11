"""Early warning on a hand-made Q2 2026: Mondays 13 Apr (12 weeks to go), 18 May (7 weeks), 8 Jun (4 weeks)."""
from datetime import date

import pytest

from forecastlib.warning import (build_units, evaluate, miss_class, miss_class_table, weeks_of_warning)
from helpers import deal, make_data, snap_row, ts

Q = (2026, 2)
A, B, C = date(2026, 4, 13), date(2026, 5, 18), date(2026, 6, 8)
IN, OUT = date(2026, 6, 20), date(2026, 7, 15)
DEAL = ("pushed", "stalled", "late_early_stage")
OWNER = ("rep_record",)


def units():
    deals = {"w": deal("w", amount=100, outcome="won", closed_ts=ts("2026-06-10T10:00")),       # won in the quarter
             "l": deal("l", amount=200, outcome="lost", closed_ts=ts("2026-06-01T10:00")),      # lost in the quarter
             "s": deal("s", amount=400, outcome="open"),                                        # slipped, still open
             "s2": deal("s2", amount=800, outcome="won", closed_ts=ts("2026-07-20T10:00")),     # slipped, then won
             "s3": deal("s3", amount=1600, outcome="lost", closed_ts=ts("2026-07-10T10:00")),   # slipped, then lost
             "w2": deal("w2", amount=50, outcome="won", closed_ts=ts("2026-06-20T10:00"))}
    cat = lambda c: {"category": c}
    snaps = {A: {"w": snap_row(expected=IN, **cat("Commit")), "l": snap_row(expected=IN, **cat("Commit")), "s": snap_row(expected=IN, **cat("Best Case")),
                 "s2": snap_row(expected=IN, **cat("Best Case")), "s3": snap_row(expected=IN, **cat("Best Case")), "w2": snap_row(expected=IN, **cat("Best Case"))},
             B: {"w": snap_row(expected=IN, **cat("Commit")), "l": snap_row(expected=IN, **cat("Commit")), "s": snap_row(expected=OUT, **cat("Best Case")),
                 "s2": snap_row(expected=IN, **cat("Best Case")), "s3": snap_row(expected=IN, **cat("Best Case")), "w2": snap_row(expected=IN, **cat("Best Case"))},
             C: {"w": snap_row(expected=IN, **cat("Commit")), "s": snap_row(expected=OUT, **cat("Best Case")), "s2": snap_row(expected=OUT, **cat("Best Case")),
                 "s3": snap_row(expected=IN, **cat("Commit")), "w2": snap_row(expected=IN, **cat("Best Case"))}}
    flags = {A: {"w": [], "l": ["pushed"], "s": ["stalled"], "s2": [], "s3": [], "w2": ["stalled"]},
             B: {"w": ["stalled"], "l": ["pushed"], "s2": [], "s3": [], "w2": []},
             C: {"w": [], "s3": ["rep_record"], "w2": []}}
    return build_units(make_data(deals=deals, snapshots=snaps), Q, flags)


def test_miss_classes_and_euros():
    t = miss_class_table(units())
    assert {k: v["deals"] for k, v in t["classes"].items()} == {"lost_in_quarter": 1, "slipped_lost": 1, "slipped_won": 1, "slipped_open": 1}
    assert t["won"] == {"deals": 2, "eur": 150} and t["slipped"] == 3 and t["slipped_later_won"] == 1
    assert miss_class(deal("x", outcome="won", closed_ts=ts("2026-06-30T23:00")), Q) is None       # last day of the quarter still counts


def test_precision_recall_base_rate_and_lift_by_hand():
    u = units()
    # lead 6: deal-level flags at 12 or 7 weeks to go are on l, s, w2 (12 weeks) and w, l (7 weeks): flagged l, s, w2, w
    r = evaluate(u, 6, DEAL, "missed")
    assert (r["universe"], r["flagged"], r["hits"], r["targets"]) == (6, 4, 2, 4)
    assert r["precision"] == 0.5 and r["recall"] == 0.5 and r["lift"] == pytest.approx(0.5 / (4 / 6))
    # lead 8: only the 12-week flags count: l, s, w2
    r8 = evaluate(u, 8, DEAL, "missed")
    assert (r8["flagged"], r8["hits"]) == (3, 2) and r8["precision"] == pytest.approx(2 / 3)
    # slipped = not won and not lost in the quarter: s, s2, s3
    rs = evaluate(u, 6, DEAL, "slipped")
    assert (rs["targets"], rs["hits"]) == (3, 1) and rs["lift"] == pytest.approx(0.25 / 0.5)
    rl = evaluate(u, 6, DEAL, "lost_in_quarter")
    assert (rl["targets"], rl["hits"]) == (1, 1) and rl["lift"] == pytest.approx(0.25 / (1 / 6))


def test_the_lead_window_counts_only_flags_raised_early_enough():
    u = units()
    # s3 is flagged by the owner-record flag only at 4 weeks to go
    assert evaluate(u, 4, OWNER, "missed")["flagged"] == 1
    assert evaluate(u, 5, OWNER, "missed")["flagged"] == 0
    # and a deal first seen with fewer weeks to go than the lead is outside the universe
    assert evaluate(u, 12, DEAL, "missed")["universe"] == 6 and evaluate(u, 13, DEAL, "missed")["universe"] == 0


def test_commit_scope_uses_the_category_at_the_time_not_later():
    u = units()
    r = evaluate(u, 6, DEAL, "missed", commit_only=True)      # Commit with 6 or more weeks to go: w and l (s3 only became Commit at 4 weeks)
    assert (r["universe"], r["flagged"], r["hits"]) == (2, 2, 1)
    assert evaluate(u, 4, DEAL, "missed", commit_only=True)["universe"] == 3      # now s3 counts


def test_naive_flag_every_best_case_deal():
    r = evaluate(units(), 6, (), "missed", naive_best_case=True)       # Best Case at 6+ weeks: s, s2, s3, w2
    assert (r["flagged"], r["hits"]) == (4, 3) and r["precision"] == 0.75 and r["recall"] == 0.75


def test_weeks_of_warning_before_the_date_moved():
    u = units()
    s = next(x for x in u if x["deal_id"] == "s")
    assert s["moved_out"] == B and next(x for x in u if x["deal_id"] == "s2")["moved_out"] == C
    assert next(x for x in u if x["deal_id"] == "s3")["moved_out"] is None
    w = weeks_of_warning(u, 4)
    assert (w["moved"], w["caught"]) == (2, 1)                       # s flagged 'stalled' at 12 weeks; s2 never flagged
    assert w["eur"] == 1200 and w["eur_caught"] == 400 and w["eur_share"] == pytest.approx(1 / 3)
    assert w["median_weeks"] == 5                                    # flag at 12 weeks, date moved at 7 weeks
    assert weeks_of_warning(u, 13)["caught"] == 0                    # nothing was flagged 13 weeks out
    assert weeks_of_warning(u, 4, names=OWNER)["caught"] == 0        # the owner flag is not a deal-level flag
