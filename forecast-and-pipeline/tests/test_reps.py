from datetime import date

from forecastlib.reps import push_rate_by_rep, wins_never_in_commit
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


def test_pull_ins_by_owner_and_quarter_counts_distinct_deals():
    from forecastlib.reps import pull_ins_by_owner_and_quarter
    deals = {"a": deal("a", owner="R07", outcome="won", closed_ts=ts("2026-06-10T10:00")),    # dated July twice, closed in June: pulled in
             "b": deal("b", owner="R07"),                                                       # dated July, still open: open-after only
             "c": deal("c", owner="R04", outcome="won", closed_ts=ts("2026-06-10T10:00"))}      # dated inside the quarter: not counted
    row = lambda d: snap_row(expected=d)
    snaps = {date(2026, 4, 6): {"a": row(date(2026, 7, 20)), "b": row(date(2026, 7, 20)), "c": row(date(2026, 6, 15))},
             date(2026, 4, 13): {"a": row(date(2026, 7, 20)), "b": row(date(2026, 7, 20)), "c": row(date(2026, 6, 15))}}
    out = pull_ins_by_owner_and_quarter(make_data(deals=deals, snapshots=snaps), [(2026, 2)])
    assert out == {"R07": {(2026, 2): (1, 2)}}


def test_rep_notes_are_counts_with_small_samples_grouped_and_no_verdict():
    from forecastlib.reps import rep_notes
    cfg = {"small_sample_deals": 20, "rep_habits": {"push_rate_multiple": 2.0, "never_commit_min_share": 0.5, "never_commit_min_wins": 10,
                                                    "record_ratio_low": 0.5, "record_ratio_high": 1.5, "window_start": "2025-12-01"}}
    names = {"R10": "R10 Ten", "R04": "R04 Four", "R05": "R05 Five", "R07": "R07 Seven"}
    commit = {"R10": {"deals": 67, "won": 4}, "R04": {"deals": 13, "won": 9}, "R05": {"deals": 30, "won": 10}, "R07": {"deals": 25, "won": 8}}
    habits = {"push": {"R10": {"pushes": 118, "deal_weeks": 1800, "per_100": 6.5}, "R04": {"pushes": 30, "deal_weeks": 1500, "per_100": 2.0},
                       "R05": {"pushes": 30, "deal_weeks": 1500, "per_100": 2.0}, "R07": {"pushes": 20, "deal_weeks": 2000, "per_100": 1.0}},
              "wins": {"R07": {"wins": 32, "never": 30, "share": 30 / 32}, "R04": {"wins": 14, "never": 2, "share": 2 / 14}}}
    notes = rep_notes(names, commit, {"deals": 148, "won": 51}, habits, cfg)
    text = "\n".join(notes)
    assert "R10 Ten: 4 of 67 Commit deals closed in the quarter (6%) against 51 of 148 (34%)" in text
    assert "R04 Four (9 of 13)" in text and "R04 Four:" not in text          # grouped as a small sample
    assert "R05 Five: " not in text and "R07 Seven: 8 of 25" not in text       # 33% and 32% against 34%: inside the band, no note
    assert "R10 Ten: 118 pushes in 1800 deal-weeks (6.5 per 100)" in text
    assert "R07 Seven: 30 of 32 wins" in text
    assert not any(w in text.lower() for w in ("bad", "poor", "sandbag", "weak", "liar", "problem"))
