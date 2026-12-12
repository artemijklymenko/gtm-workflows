"""Puts the repository root and the build folder on sys.path so `agentkit` and `dealassist` import however pytest starts."""
import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
ROOT = BUILD.parents[1]
for p in (str(ROOT), str(BUILD)):
    if p not in sys.path:
        sys.path.insert(0, p)


import pytest  # noqa: E402


@pytest.fixture(scope="session")
def baseline_run():
    """The whole eval suite with the rules baseline, run once per test session."""
    from dealassist.config import BUILD, data_dir, load_config, notes_path
    from dealassist.data import load_dataset
    from dealassist.evalrun import run_suite
    from dealassist.session import baseline_client

    from agentkit.manifest import load_manifest
    cfg = load_config()
    ds = load_dataset(data_dir(cfg), notes_path(cfg))
    pass_bar = load_manifest(BUILD / "agent.yaml")["evals"]["pass_bar"]
    return run_suite(baseline_client(), cfg, ds, BUILD / "evals" / "cases.yaml", pass_bar)
