from datetime import date

from forecastlib.pushes import (detect_pushes, push_counts, push_rate_by_weeks, bulk_edit_snapshots,
                                win_rate_by_push_count)
from helpers import deal, snap_row

D1, D2, D3 = date(2026, 3, 2), date(2026, 3, 9), date(2026, 3, 16)


def snaps():
    return {
        D1: {"a": snap_row(expected=date(2026, 3, 20)), "b": snap_row(expected=date(2026, 3, 20)),
             "c": snap_row(expected=date(2026, 3, 20)), "e": snap_row(expected=date(2026, 3, 20))},
        D2: {"a": snap_row(expected=date(2026, 3, 27)),   # +7 days: a push (threshold is 'or more')
             "b": snap_row(expected=date(2026, 3, 25)),   # +5 days: not a push
             "c": snap_row(expected=date(2026, 3, 10)),   # moved earlier: not a push
             "d": snap_row(expected=date(2026, 3, 30)),   # new deal: cannot be pushed
             "e": snap_row(expected=date(2026, 4, 20))},  # +31 days, leaves the quarter
        D3: {"a": snap_row(expected=date(2026, 4, 17)),   # +21 days, leaves the quarter
             "b": snap_row(expected=date(2026, 4, 1)),    # +7 days from 25 Mar: a push
             "d": snap_row(expected=date(2026, 3, 30))},
    }


def test_detect_pushes_hand_computed():
    pushes = detect_pushes(snaps(), 7)
    got = {(p["deal_id"], p["snapshot_date"], p["days"]) for p in pushes}
    assert got == {("a", D2, 7), ("e", D2, 31), ("a", D3, 21), ("b", D3, 7)}


def test_push_flags_quarter_and_weeks():
    pushes = {(p["deal_id"], p["snapshot_date"]): p for p in detect_pushes(snaps(), 7)}
    assert pushes[("e", D2)]["left_quarter"] is True
    assert pushes[("a", D2)]["left_quarter"] is False
    assert pushes[("a", D3)]["left_quarter"] is True
    # Monday 2 Mar: 30 days to 31 Mar -> weeks to end of 9 Mar = ceil(23/7) = 4
    assert pushes[("a", D2)]["weeks_to_end"] == 4
    assert pushes[("a", D3)]["weeks_to_end"] == 3


def test_threshold_is_configurable():
    assert len(detect_pushes(snaps(), 5)) == 5      # b's +5 now counts
    assert len(detect_pushes(snaps(), 30)) == 1     # only e


def test_push_counts_no_lookahead():
    pushes = detect_pushes(snaps(), 7)
    assert push_counts(pushes, D2) == {"a": 1, "e": 1}
    assert push_counts(pushes, D3) == {"a": 2, "e": 1, "b": 1}
    assert push_counts(pushes) == push_counts(pushes, D3)


def test_push_rate_by_weeks():
    s = snaps()
    pushes = detect_pushes(s, 7)
    rate = push_rate_by_weeks(s, pushes)
    # 9 Mar (4 weeks): in-quarter deals open in both snapshots = a,b,c,e (4); in-quarter pushes = a, e (2)
    assert rate[4] == {"pushes": 2, "observations": 4, "rate": 0.5}
    # 16 Mar (3 weeks): a, b, (d is new in D2, was in D2 with expected 30 Mar -> in quarter) = a, b, d
    assert rate[3]["observations"] == 3 and rate[3]["pushes"] == 2


def test_bulk_edit_detector():
    s = snaps()
    pushes = detect_pushes(s, 7)
    flagged = bulk_edit_snapshots(s, pushes, 0.6)
    assert [f["snapshot_date"] for f in flagged] == [D3]    # 2 of 3 = 0.67
    assert bulk_edit_snapshots(s, pushes, 0.9) == []


def test_win_rate_by_push_count():
    pushes = detect_pushes(snaps(), 7)       # a: 2 pushes, b: 1, e: 1
    deals = {"a": deal("a", outcome="lost"), "b": deal("b", outcome="won"),
             "e": deal("e", outcome="won"), "x": deal("x", outcome="won"),
             "y": deal("y", outcome="lost"), "z": deal("z", outcome="open"),
             "old": deal("old", outcome="won", cohort="pre_window")}
    out = win_rate_by_push_count(deals, pushes)
    assert out[0] == {"deals": 2, "won": 1, "win_rate": 0.5}      # x, y
    assert out[1] == {"deals": 2, "won": 2, "win_rate": 1.0}      # b, e
    assert out[2] == {"deals": 1, "won": 0, "win_rate": 0.0}      # a
    assert 3 not in out


def test_win_rate_by_push_count_can_exclude_a_source():
    pushes = detect_pushes(snaps(), 7)
    deals = {"a": deal("a", outcome="lost", source="inbound"), "e": deal("e", outcome="won", source="expansion"),
             "b": deal("b", outcome="won", source="inbound")}
    out = win_rate_by_push_count(deals, pushes, exclude_sources=("expansion",))
    assert 1 in out and out[1] == {"deals": 1, "won": 1, "win_rate": 1.0}     # e is gone; only b has one push
