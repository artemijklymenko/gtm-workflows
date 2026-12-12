import sys
from pathlib import Path

import pytest

BUILD = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BUILD))
sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """One full run into a temporary copy of the build folders. Returns the dict from run.main(full=True)."""
    import run as run_module

    root = tmp_path_factory.mktemp("build")
    return run_module.main(root=root, quiet=True, full=True)


@pytest.fixture(scope="session")
def isolated(built, tmp_path_factory):
    """One 45-day monitor run on a copy of inputs/ with no answer folder anywhere near it. It is shared by the isolation
    test and the oracle test, so the simulation is not repeated. The oracle comparison is made on every day of world C."""
    import shutil

    import oracle
    from dqmon import pipeline

    root = tmp_path_factory.mktemp("isolated")
    D, cfg = built["dirs"], built["cfg"]
    shutil.copytree(D["inputs"], root / "inputs")
    assert not (root / "answer").exists()
    days, mismatches = [], []

    def observe(day, state, current):
        mine = {(f["rule_id"], f["record"]) for f in current if f["rule_id"] in oracle.RULES}
        theirs = oracle.expected(state, day, cfg["thresholds"]["stale_days"], cfg["thresholds"]["amount_min_eur"], cfg["thresholds"]["amount_max_eur"])
        if mine != theirs:
            mismatches.append((day, sorted(mine ^ theirs)[:5]))
        days.append(day)

    worlds, q, rules, base = pipeline.run_monitor(cfg, root / "inputs", observer=observe)
    pipeline.write_outputs(cfg, worlds, q, root / "out")
    return {"root": root, "days": days, "mismatches": mismatches, "quarantine": q}
