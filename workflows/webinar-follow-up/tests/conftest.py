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
def isolated_inputs(tmp_path_factory):
    """A copy of the committed inputs and nothing else: no answer folder and no generator config anywhere near."""
    import shutil
    root = tmp_path_factory.mktemp("isolated")
    shutil.copytree(HERE / "inputs", root / "inputs")
    assert not (root / "answer").exists()
    return root / "inputs"


@pytest.fixture(scope="session")
def result(cfg, isolated_inputs):
    """One full run, made once for the whole session, over a copy of the committed inputs. Nothing is written to the build folder."""
    from webinarflow.pipeline import run_all
    return run_all(cfg, isolated_inputs)


@pytest.fixture(scope="session")
def written(result, tmp_path_factory):
    from webinarflow.writers import write_all
    out = tmp_path_factory.mktemp("out")
    write_all(result, out)
    return out
