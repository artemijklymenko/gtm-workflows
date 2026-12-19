"""Load config.yaml."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent          # workflows/forecast-and-pipeline/


def find_repo_root(start=None):
    """Walk up from this file to the folder that holds data/out/accounts.csv."""
    here = Path(start or __file__).resolve()
    for folder in here.parents:
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")


REPO_ROOT = find_repo_root()


def load_config(path=None):
    """Read the YAML config into a dict."""
    with open(path or ROOT / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
