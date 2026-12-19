import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parent.parent
for p in (str(HERE), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402
from meetcrm.config import load_config  # noqa: E402
from meetcrm.extract import baseline_extract  # noqa: E402
from meetcrm.pipeline import run_pipeline  # noqa: E402
from meetcrm.simreview import load_truth, make_reviewer  # noqa: E402

from agentkit.model import BaselineClient  # noqa: E402


def baseline_client():
    return BaselineClient({"extract_update": baseline_extract})


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def full_run(tmp_path_factory, cfg):
    """One full baseline run into a temporary folder, shared by every test that needs the finished state."""
    out = tmp_path_factory.mktemp("run")
    run = run_pipeline(cfg, HERE / "inputs", out, baseline_client(), make_reviewer(load_truth(HERE / "answer"), cfg))
    return run, out
