"""The same deals in a different order must give the same statements."""
import csv
import random
import shutil

import pytest

from commcalc.common import BUILD, load_config, repo_root
from commcalc.inputs import build_context
from commcalc.plancost import run_lines


def shuffled_context(tmp_path, seed):
    root = repo_root()
    (tmp_path / "data").mkdir()
    (tmp_path / "inputs").mkdir()
    rng = random.Random(seed)
    for src in [root / "data" / "out" / n for n in ("reps.csv", "deals.csv", "customers.csv", "deal_stage_history.csv")] + \
               [BUILD / "inputs" / n for n in ("extra_reps.csv", "extra_deals.csv", "extra_stage_history.csv", "post_close_changes.csv", "disputes.csv", "large_deal_approvals.csv")]:
        rows = list(csv.reader(open(src, newline="")))
        head, body = rows[0], rows[1:]
        rng.shuffle(body)
        dst = (tmp_path / "data" if src.parent.name == "out" else tmp_path / "inputs") / src.name
        with open(dst, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head)
            w.writerows(body)
    shutil.copy(BUILD / "config.yaml", tmp_path / "config.yaml")
    shutil.copy(BUILD / "plan.yaml", tmp_path / "plan.yaml")
    cfg = load_config(tmp_path)
    cfg["data_dir"] = str(tmp_path / "data")
    return build_context(cfg)


@pytest.mark.parametrize("seed", [1, 2])
def test_shuffling_every_input_file_changes_nothing(built, tmp_path, seed):
    from commcalc.engine import Ledger, compute_month
    from commcalc.common import months_between
    ctx = shuffled_context(tmp_path, seed)
    ledger, state = Ledger(), {}
    for m in months_between(ctx.cfg["first_attainment_month"], ctx.cfg["last_month"]):
        lines, state = compute_month(ctx, m, state, ledger)
        ledger.add(lines)
    assert ledger.lines == built.ledger.lines
