import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

import pytest  # noqa: E402

from commcalc.common import load_config  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """The whole pipeline once, with locking, into a temporary folder."""
    from commcalc.pipeline import run_pipeline
    out = tmp_path_factory.mktemp("out")
    res = run_pipeline(out_dir=out, rebuild=True)
    return res
