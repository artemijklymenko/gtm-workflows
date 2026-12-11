import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import shutil  # noqa: E402

import pytest  # noqa: E402

from stackaudit.config import load_config  # noqa: E402
from stackaudit.load import load_all  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def data(cfg):
    return load_all(HERE / "inputs", cfg)


@pytest.fixture
def inputs_copy(tmp_path):
    dst = tmp_path / "inputs"
    shutil.copytree(HERE / "inputs", dst)
    return dst
