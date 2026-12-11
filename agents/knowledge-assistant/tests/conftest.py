"""Puts the build folder and the repository root on sys.path so `knowassist` and `agentkit` import however pytest starts."""
import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
ROOT = BUILD.parents[1]
for p in (str(ROOT), str(BUILD)):
    if p not in sys.path:
        sys.path.insert(0, p)
