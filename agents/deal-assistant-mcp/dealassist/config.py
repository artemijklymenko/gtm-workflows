"""Loads config.yaml and finds the repository root and the build folder. No path depends on the current directory."""
from datetime import date
from pathlib import Path

import yaml

from agentkit.paths import repo_root

BUILD = Path(__file__).resolve().parents[1]


class ConfigError(Exception):
    """config.yaml is missing or has a wrong value."""


def root():
    return repo_root(BUILD)


def load_config(path=None):
    p = Path(path) if path else BUILD / "config.yaml"
    if not p.is_file():
        raise ConfigError(f"config not found: {p}")
    try:
        cfg = yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        raise ConfigError(f"config is not valid YAML: {str(e)[:120]}")
    if not isinstance(cfg, dict):
        raise ConfigError("config must be a mapping")
    for key in ("seed", "as_of", "data", "limits", "rules", "proposals", "budget"):
        if key not in cfg:
            raise ConfigError(f"config is missing {key!r}")
    cfg["as_of"] = cfg["as_of"] if isinstance(cfg["as_of"], date) else date.fromisoformat(str(cfg["as_of"]))
    return cfg


def data_dir(cfg):
    return root() / cfg["data"]["dir"]


def notes_path(cfg):
    return BUILD / cfg["data"]["notes_file"]
