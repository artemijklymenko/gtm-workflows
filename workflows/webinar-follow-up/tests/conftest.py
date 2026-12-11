import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from webinarflow.common import load_config  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def result(cfg):
    """One full run over the committed inputs. Nothing is written to the build folder."""
    from webinarflow.pipeline import run_all
    return run_all(cfg)


@pytest.fixture(scope="session")
def written(result, tmp_path_factory):
    from webinarflow.writers import write_all
    out = tmp_path_factory.mktemp("out")
    write_all(result, out)
    return out
