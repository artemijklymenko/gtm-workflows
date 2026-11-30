"""Load config.yaml."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent          # forecast-and-pipeline/
REPO_ROOT = ROOT.parent


def load_config(path=None):
    """Read the YAML config into a dict."""
    with open(path or ROOT / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
