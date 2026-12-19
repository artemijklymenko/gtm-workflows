import datetime as dt
import os

from segcov import load

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = load.load_config(os.path.join(HERE, "..", "config.yaml"))


def deal(i, cohort="in_window", source="inbound", outcome="won", close="2026-03-01"):
    return {"deal_id": i, "cohort": cohort, "source": source, "outcome": outcome,
            "close_date": dt.date.fromisoformat(close) if outcome != "open" or close else None}


FIX = [
    deal("a"),
    deal("b", cohort="pre_window"),
    deal("c", cohort="legacy_customer"),
    deal("d", source="expansion"),
    deal("e", outcome="open", close="2026-12-01"),
    deal("f", outcome="lost", close="2026-10-01"),
]


def ids(ds):
    return [d["deal_id"] for d in ds]


def test_only_in_window_new_business_by_default():
    assert ids(load.deals_in_scope(FIX, CFG)) == ["a", "e", "f"]


def test_closed_only_drops_open():
    assert ids(load.deals_in_scope(FIX, CFG, closed_only=True)) == ["a", "f"]


def test_expansion_included_when_asked():
    assert "d" in ids(load.deals_in_scope(FIX, CFG, new_business_only=False))


def test_closed_by_cutoff_keeps_only_earlier_closed():
    cut = dt.date(2026, 8, 31)
    assert ids(load.deals_in_scope(FIX, CFG, closed_by=cut)) == ["a"]


def test_committed_data_counts():
    t = load.load_tables(CFG["data_dir_abs"])
    assert len(t["deals"]) == 958
    in_scope = load.deals_in_scope(t["deals"], CFG)
    assert len(in_scope) == 682 - 85          # 85 in-window expansion deals
    assert len(load.deals_in_scope(t["deals"], CFG, closed_only=True)) == 401
