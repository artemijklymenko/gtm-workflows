from datetime import date

import pytest

from forecastlib.forecast import forecast_at
from forecastlib.pullin import bias_note, concentration, decompose, late_wins, pull_in_deals
from helpers import deal, make_data, snap_row, ts

S = date(2026, 5, 4)                 # Monday, Q2, 9 weeks to go
CFG = {"forecast": {"horizon_buckets": [[13, 9], [8, 5], [4, 1]], "pull_in_buckets": [[13, 9], [8, 1]]}}


def fixture():
    deals = {
        "w": deal("w", amount=1000, outcome="won", closed_ts=ts("2026-04-20T10:00")),     # already won before S
        "a": deal("a", amount=10000, outcome="won", closed_ts=ts("2026-06-10T10:00")),    # Commit, due in quarter, won
        "b": deal("b", amount=20000, outcome="lost", closed_ts=ts("2026-06-12T10:00"), category="Best Case"),
        "c": deal("c", amount=4000, outcome="won", closed_ts=ts("2026-05-20T10:00"), category="Pipeline"),
        "d": deal("d", amount=8000, outcome="won", closed_ts=ts("2026-06-25T10:00")),     # dated July, closed in June: a pull-in
        "e": deal("e", amount=3000, outcome="won", closed_ts=ts("2026-06-28T10:00")),     # created after S
        "f": deal("f", amount=5000, outcome="won", closed_ts=ts("2026-07-02T10:00"))}     # dated July, closed in July: not Q2
    snap = {"a": snap_row(amount=10000, category="Commit", expected=date(2026, 6, 15)),
            "b": snap_row(amount=20000, category="Best Case", expected=date(2026, 6, 20)),
            "c": snap_row(amount=4000, category="Pipeline", expected=date(2026, 6, 1)),
            "d": snap_row(amount=8000, category="Commit", expected=date(2026, 7, 20)),
            "f": snap_row(amount=5000, category="Commit", expected=date(2026, 7, 20))}
    return make_data(deals=deals, snapshots={S: snap})


def weights(rate=0.25):
    team = {"bucket": {(c, 0): {"rate": r, "n": 20, "wins": 0} for c, r in (("Commit", 0.5), ("Best Case", 0.2), ("Pipeline", 0.1))}}
    return {"team": team, "reps": {}, "pull_in": {"bucket": {0: {"rate": rate}, 1: {"rate": 0.0}}}}


def test_late_wins_split_by_where_the_deal_stood():
    lw = late_wins(fixture(), S)
    assert lw["due"] == {"Commit": 10000, "Pipeline": 4000} and lw["pull_in"] == 8000 and lw["new"] == 3000
    # f closed in Q3 and w closed before S, so neither is a late win of Q2


def test_decomposition_adds_up_and_matches_hand_computation():
    data = fixture()
    f = forecast_at(data, S, "team_cb", weights(), CFG)
    d = decompose(data, S, f, "team_cb")
    assert d["actual"] == 1000 + 25000 and f["expected"] == 1000 + 9000
    assert d["parts"] == {"weighting": -1000, "ignored": -4000, "pull_in": -8000, "new": -3000}
    assert d["error"] == f["expected"] - d["actual"] == -16000


def test_pull_in_term_is_rate_times_open_deals_dated_after_the_quarter():
    data = fixture()
    f = forecast_at(data, S, "team_all_pullin", weights(0.25), CFG)
    assert f["pull_in_term"] == pytest.approx(0.25 * (8000 + 5000))        # d and f are both dated after Q2
    base = forecast_at(data, S, "team_all", weights(), CFG)
    assert f["expected"] == pytest.approx(base["expected"] + 3250) and base["pull_in_term"] == 0
    d = decompose(data, S, f, "team_all_pullin")
    assert d["parts"]["pull_in"] == pytest.approx(3250 - 8000)
    assert sum(d["parts"].values()) == pytest.approx(f["expected"] - d["actual"])


def test_pull_in_deals_use_the_last_date_before_closing():
    rows = pull_in_deals(fixture(), [(2026, 2)])
    assert [(r["deal_id"], r["days_after"]) for r in rows] == [("d", 20)]


def test_concentration_and_bias_note():
    c = concentration([{"amount": 100}, {"amount": 50}, {"amount": 25}, {"amount": 25}], top=2)
    assert (c["deals"], c["eur"], c["top_share"]) == (4, 200, 0.75)
    rows = [{"quarter": (2026, 1), "method": "team_all", "weeks": 5, "error": -10, "actual": 100, "parts": {"pull_in": -8}},
            {"quarter": (2026, 2), "method": "team_all", "weeks": 5, "error": 5, "actual": 100, "parts": {"pull_in": -5}},
            {"quarter": (2026, 3), "method": "team_all", "weeks": 5, "error": -20, "actual": 100, "parts": {"pull_in": -10}}]
    n = bias_note(rows, 5, date(2026, 8, 24))          # Q3 not finished on 24 Aug: only Q1 and Q2 count
    assert n["n"] == 2 and n["low_quarters"] == 1 and n["mean"] == pytest.approx(-0.025)
    assert n["pull_in_part"] == pytest.approx(-0.065)


def test_pull_in_rates_use_only_finished_quarters():
    from forecastlib.pullin import pull_in_rates
    # Q1 is finished at AS_OF. Two open deals dated after Q1 on the Q1 Monday; one closes inside Q1 after that Monday.
    # The same pattern in Q2 (not finished at AS_OF) must not count.
    q1, q2 = date(2026, 1, 12), date(2026, 5, 4)
    deals = {"p": deal("p", outcome="won", closed_ts=ts("2026-02-20T10:00")),
             "q": deal("q", outcome="lost", closed_ts=ts("2026-05-30T10:00")),
             "r": deal("r", outcome="won", closed_ts=ts("2026-06-20T10:00")),
             "s": deal("s", outcome="open")}
    snaps = {q1: {"p": snap_row(expected=date(2026, 4, 20)), "q": snap_row(expected=date(2026, 4, 20))},
             q2: {"r": snap_row(expected=date(2026, 7, 20)), "s": snap_row(expected=date(2026, 7, 20))}}
    data = make_data(deals=deals, snapshots=snaps)
    out = pull_in_rates(data, date(2026, 4, 6), [[13, 9], [8, 1]])
    assert out["quarters"] == [(2026, 1)]
    assert out["bucket"][0] == {"rate": 0.5, "obs": 2, "pulled": 1, "deals": 1, "eur": 1000}
    assert out["bucket"][1]["obs"] == 0 and out["bucket"][1]["rate"] == 0.0        # the Q2 rows are not used
    # a later date adds Q2 to the finished quarters and the rate changes: the quarter enters only once it is over
    later = pull_in_rates(data, date(2026, 7, 6), [[13, 9], [8, 1]])
    assert later["quarters"] == [(2026, 1), (2026, 2)] and later["bucket"][0]["obs"] == 4 and later["bucket"][0]["pulled"] == 2
