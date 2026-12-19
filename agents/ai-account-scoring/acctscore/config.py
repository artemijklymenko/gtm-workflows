"""Load config.yaml and resolve paths."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def find_repo_root():
    """Walk up from this file to the folder that holds data/out/accounts.csv."""
    for folder in Path(__file__).resolve().parents:
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")


REPO_ROOT = find_repo_root()


def load_config(path=None):
    """Read the YAML config. Default is agents/ai-account-scoring/config.yaml."""
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path) as f:
        return yaml.safe_load(f)
