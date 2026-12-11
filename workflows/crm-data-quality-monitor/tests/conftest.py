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
