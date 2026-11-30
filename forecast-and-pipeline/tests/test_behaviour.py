from datetime import date

from forecastlib.behaviour import push_rate_by_rep, wins_never_in_commit
from forecastlib.pushes import detect_pushes
from helpers import deal, make_data, snap_row, ts

D1, D2, D3 = date(2026, 3, 2), date(2026, 3, 9), date(2026, 3, 16)


def fixture():
    deals = {"a": deal("a", owner="R10"), "b": deal("b", owner="R10"), "c": deal("c", owner="R07"),
             "w1": deal("w1", owner="R07", outcome="won", closed_ts=ts("2026-03-10T10:00")),
             "w2": deal("w2", owner="R07", outcome="won", closed_ts=ts("2026-03-12T10:00")),
             "w3": deal("w3", owner="R10", outcome="won", closed_ts=ts("2026-03-14T10:00")),
             "w4": deal("w4", owner="R10", outcome="won", closed_ts=ts("2026-01-14T10:00"))}      # before `since`
    snaps = {D1: {"a": snap_row(expected=date(2026, 3, 20)), "b": snap_row(expected=date(2026, 3, 20)),
                  "c": snap_row(expected=date(2026, 3, 20)), "w1": snap_row(category="Best Case", expected=date(2026, 3, 20)),
                  "w2": snap_row(category="Pipeline", expected=date(2026, 3, 20)), "w3": snap_row(category="Commit", expected=date(2026, 3, 20))},
             D2: {"a": snap_row(expected=date(2026, 4, 20)), "b": snap_row(expected=date(2026, 3, 20)),
                  "c": snap_row(expected=date(2026, 3, 20)), "w1": snap_row(category="Best Case", expected=date(2026, 3, 20)),
                  "w2": snap_row(category="Pipeline", expected=date(2026, 3, 20)), "w3": snap_row(category="Commit", expected=date(2026, 3, 20))},
             D3: {"a": snap_row(expected=date(2026, 5, 20)), "b": snap_row(expected=date(2026, 3, 20)),
                  "c": snap_row(expected=date(2026, 3, 20))}}
    return make_data(deals=deals, snapshots=snaps)


def test_push_rate_by_rep_hand_computed():
    data = fixture()
    pushes = detect_pushes(data.snapshots, 7)           # a pushed twice
    r = push_rate_by_rep(data, pushes, D3)
    # R10 deal-weeks: a, b in D2 and D3 = 4, plus w3 in D2 = 5; pushes 2 -> 40 per 100
    assert r["R10"]["pushes"] == 2 and r["R10"]["deal_weeks"] == 5 and r["R10"]["per_100"] == 40
    assert r["R07"]["pushes"] == 0
    # as of D2 only the first push counts
    assert push_rate_by_rep(data, pushes, D2)["R10"]["pushes"] == 1


def test_wins_never_in_commit():
    data = fixture()
    r = wins_never_in_commit(data, D3, date(2026, 3, 1))
    assert r["R07"] == {"wins": 2, "never": 2, "share": 1.0}      # sandbagger: best case and pipeline only
    assert r["R10"] == {"wins": 1, "never": 0, "share": 0.0}      # w4 closed before `since`
    # no lookahead: viewed from D1 nothing has closed yet except nothing before D1
    assert wins_never_in_commit(data, date(2026, 3, 9), date(2026, 3, 1)) == {}
