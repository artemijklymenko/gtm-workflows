"""Load config.yaml and resolve paths."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config(path=None):
    """Read the YAML config. Default is ai-account-scoring/config.yaml."""
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path) as f:
        return yaml.safe_load(f)
