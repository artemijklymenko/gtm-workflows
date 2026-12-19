"""Find the repository root without relying on the current directory or a fixed depth."""
from pathlib import Path

MARKER = Path("data") / "out" / "accounts.csv"


def repo_root(start=None):
    """Walk up from `start` (a file or folder, default this file) to the folder that holds data/out/accounts.csv."""
    here = Path(start if start is not None else __file__).resolve()
    for folder in [here] + list(here.parents):
        if (folder / MARKER).is_file():
            return folder
    raise FileNotFoundError(f"no folder above {here} contains {MARKER.as_posix()}")
