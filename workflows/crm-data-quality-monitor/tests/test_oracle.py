"""The scanner against a separately written implementation, on every simulated day."""
import oracle
from dqmon import sim
from dqmon.scan import scan_fields


def test_scanner_agrees_with_the_oracle_on_every_day(built):
    cfg, rules, D = built["cfg"], built["rules"], built["dirs"]
    q = []
    base, arrivals, edits, decisions = sim.load_inputs(D["inputs"], q)
    w = sim.World("C", cfg, rules, base, arrivals, edits, decisions)
    days = []

    def observe(day, state, current):
        mine = {(f["rule_id"], f["record"]) for f in current if f["rule_id"] in oracle.RULES}
        theirs = oracle.expected(state, day, cfg["thresholds"]["stale_days"], cfg["thresholds"]["amount_min_eur"], cfg["thresholds"]["amount_max_eur"])
        assert mine == theirs, (day, sorted(mine ^ theirs)[:5])
        days.append(day)

    w.observer = observe
    w.run()
    assert len(days) == cfg["days"]
    assert not q
