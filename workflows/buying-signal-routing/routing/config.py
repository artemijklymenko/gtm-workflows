"""Load config.yaml."""
import yaml

from .common import HERE


def load_config(path=None):
    with open(path or HERE / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
