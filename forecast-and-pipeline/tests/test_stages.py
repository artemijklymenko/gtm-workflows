from datetime import date

from forecastlib.stages import (completed_stays, typical_table, lookup_typical, stage_entered,
                                stalled_deals, stage_summary)
from helpers import deal, make_data, snap_row, ts

OPEN = ["Discovery", "Qualified", "Proposal"]
CFG = {"stalled": {"multiplier": 2.0, "min_stays_for_split": 2}}


def fixture():
    # Qualified stays (days): a 10, b 20, c 30 forward; d 100 lost; e ends after the cutoff.
    def hist(start, days_q, nxt="Proposal", end_extra=None):
        t0 = ts(start)
        from datetime import timedelta
        t1 = t0 + timedelta(days=days_q)
        rows = [(t0, None, "Qualified", 1), (t1, "Qualified", nxt, 1)]
        return rows
    history = {"a": hist("2026-01-01T00:00", 10), "b": hist("2026-01-01T00:00", 20),
               "c": hist("2026-01-01T00:00", 30), "d": hist("2026-01-01T00:00", 100, "Closed Lost"),
               "e": hist("2026-06-01T00:00", 40),
               # f: still in Qualified at the cutoff, entered 2026-03-01
               "f": [(ts("2026-03-01T00:00"), None, "Qualified", 1)]}
    deals = {"a": deal("a", size_band="SMB"), "b": deal("b", size_band="SMB"), "c": deal("c", size_band="Mid-Market"),
             "d": deal("d"), "e": deal("e"), "f": deal("f", size_band="Mid-Market")}
    return make_data(deals=deals, history=history)


CUT = ts("2026-05-01T00:00")


def test_completed_stays_exclude_running_and_future():
    stays = completed_stays(fixture(), CUT, OPEN)
    assert sorted((s["deal_id"], round(s["days"]), s["forward"]) for s in stays) == [
        ("a", 10, True), ("b", 20, True), ("c", 30, True), ("d", 100, False)]


def test_typical_is_median_of_forward_stays_only():
    table = typical_table(completed_stays(fixture(), CUT, OPEN))
    assert table[("Qualified", None, None)] == (20, 3)          # median of 10, 20, 30; the lost 100 is ignored
    assert table[("Qualified", "SMB", None)] == (15, 2)         # median of 10, 20
    assert table[("Qualified", "Mid-Market", None)] == (30, 1)
    assert table[("Qualified", "SMB", "inbound")] == (15, 2)


def test_lookup_uses_size_band_only_with_enough_stays():
    table = typical_table(completed_stays(fixture(), CUT, OPEN))
    assert lookup_typical(table, "Qualified", "SMB", "inbound", 2) == (15, 2, "stage+size band+source")
    assert lookup_typical(table, "Qualified", "SMB", "partner", 2) == (15, 2, "stage+size band")   # no partner stays
    assert lookup_typical(table, "Qualified", "Mid-Market", "inbound", 2) == (20, 3, "stage")      # 1 stay < 2
    assert lookup_typical(table, "Proposal", "SMB", "inbound", 2) is None


def test_stage_entered_ignores_future_changes():
    data = fixture()
    assert stage_entered(data, "a", ts("2026-01-05T00:00")) == ("Qualified", ts("2026-01-01T00:00"))
    assert stage_entered(data, "a", ts("2026-02-01T00:00"))[0] == "Proposal"
    assert stage_entered(data, "f", ts("2026-02-01T00:00")) is None


def test_stalled_detection_hand_computed():
    data = fixture()
    # At 2026-05-01, f has been in Qualified for 61 days. Mid-Market has 1 stay, so typical = stage median 20.
    # 61 > 2 x 20 -> stalled, ratio 3.05.
    data.snapshots = {date(2026, 5, 1): {"f": snap_row(stage="Qualified")}}
    table = typical_table(completed_stays(data, CUT, OPEN))
    res = stalled_deals(data, date(2026, 5, 1), CUT, table, CFG)
    assert len(res) == 1 and res[0]["stalled"] is True
    assert res[0]["days_in_stage"] == 61 and res[0]["typical_days"] == 20
    assert round(res[0]["ratio"], 2) == 3.05
    # exactly at the threshold is not stalled: multiplier 3.05... use a bigger multiplier
    cfg = {"stalled": {"multiplier": 61 / 20, "min_stays_for_split": 2}}
    assert stalled_deals(data, date(2026, 5, 1), CUT, table, cfg)[0]["stalled"] is False


def test_stage_summary():
    s = stage_summary(completed_stays(fixture(), CUT, OPEN))["Qualified"]
    assert s["forward_n"] == 3 and s["forward_median"] == 20 and s["lost_n"] == 1 and s["lost_median"] == 100


def test_typical_time_is_the_median_not_the_mean():
    # Forward Qualified stays of 5, 6 and 100 days: median 6, mean 37. One long stay must not move the typical.
    from datetime import timedelta
    history, deals = {}, {}
    for name, days in (("a", 5), ("b", 6), ("c", 100)):
        t0 = ts("2026-01-01T00:00")
        history[name] = [(t0, None, "Qualified", 1), (t0 + timedelta(days=days), "Qualified", "Proposal", 1)]
        deals[name] = deal(name)
    table = typical_table(completed_stays(make_data(deals=deals, history=history), CUT, OPEN))
    assert table[("Qualified", None, None)] == (6, 3)
