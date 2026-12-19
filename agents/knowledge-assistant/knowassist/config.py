"""Paths and the loaded config. Everything else in the package takes these as arguments."""
from datetime import date
from pathlib import Path

import yaml

from agentkit.paths import repo_root

BUILD = Path(__file__).resolve().parents[1]


def root():
    return repo_root(__file__)


def _plain(obj):
    """YAML turns 2026-11-30 into a date. Keep dates as ISO text so every later step compares strings."""
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_plain(v) for v in obj]
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def load_config(path=None):
    path = Path(path) if path else BUILD / "config.yaml"
    return _plain(yaml.safe_load(path.read_text()))


def data_path(cfg, name):
    return root() / cfg["data_dir"] / name
