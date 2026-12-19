import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BUILD))
for parent in BUILD.parents:
    if (parent / "data" / "out" / "accounts.csv").is_file():
        sys.path.insert(0, str(parent))
        break
