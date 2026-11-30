import random

from fixtures import make_deal
from segcov import nulltest


def test_shuffle_keeps_outcomes_and_segment_counts():
    ds = [make_deal(f"d{i}", f"R{i % 3}", "A" if i < 6 else "B", "won" if i % 2 else "lost") for i in range(12)]
    out = nulltest.shuffle_owners(ds, random.Random(1))
    key = lambda d: d["deal_id"]
    a = {d["deal_id"]: d for d in ds}
    assert sorted(map(key, out)) == sorted(map(key, ds))
    assert all(d["outcome"] == a[d["deal_id"]]["outcome"] and d["segment_id"] == a[d["deal_id"]]["segment_id"] for d in out)
    for seg in "AB":
        assert sorted(d["owner_ae_id"] for d in out if d["segment_id"] == seg) == \
            sorted(d["owner_ae_id"] for d in ds if d["segment_id"] == seg)


def test_shuffle_is_deterministic_for_a_seed():
    ds = [make_deal(f"d{i}", f"R{i % 4}", "A", "won") for i in range(20)]
    a = nulltest.shuffle_owners(ds, random.Random(5))
    b = nulltest.shuffle_owners(ds, random.Random(5))
    assert [d["owner_ae_id"] for d in a] == [d["owner_ae_id"] for d in b]
