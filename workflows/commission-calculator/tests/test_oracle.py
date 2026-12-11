"""Compare every line of every rep and month with the second implementation."""
from decimal import Decimal

from oracle import compute

from commcalc.common import BUILD, repo_root


def main_keys(res):
    out = {}
    for x in res.ledger.lines:
        tok = x["token"]
        if x["kind"] == "dispute":
            tok = "DSP:DSP-" + x["line_id"].rsplit("-DSP-", 1)[1]
        k = (x["period"], x["rep_id"], x["deal_id"], tok, x["kind"])
        out[k] = out.get(k, Decimal(0)) + Decimal(x["amount_eur"])
    return out


def test_every_line_agrees_with_the_second_implementation(built):
    other, quarantined = compute(repo_root(), BUILD)
    mine = main_keys(built)
    other = {k: v for k, v in other.items() if v != 0}
    mine = {k: v for k, v in mine.items() if v != 0}
    only_main = sorted(set(mine) - set(other))
    only_other = sorted(set(other) - set(mine))
    assert not only_main and not only_other, (only_main[:5], only_other[:5])
    diffs = [(k, mine[k], other[k]) for k in mine if Decimal(other[k].numerator) / Decimal(other[k].denominator) != mine[k]]
    assert not diffs, diffs[:5]
    assert len(mine) > 500
