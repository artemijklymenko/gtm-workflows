"""Puts the repository root on sys.path so `import agentkit` works however pytest is started."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.insert(0, p)


def sub(tmp_path, check):
    """A fresh folder per check, so grouped checks never share files."""
    d = Path(tmp_path) / check.__name__
    d.mkdir(parents=True, exist_ok=True)
    return d
