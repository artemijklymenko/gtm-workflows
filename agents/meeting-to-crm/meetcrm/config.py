"""Config and paths. The repository root is found by walking up to data/out/accounts.csv."""
import sys
from datetime import date
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent          # the build folder
ROOT = HERE.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentkit.paths import repo_root  # noqa: E402

REPO_ROOT = repo_root(__file__)


class ConfigError(Exception):
    """config.yaml is missing or wrong."""


def load_config(path=None):
    p = Path(path) if path else HERE / "config.yaml"
    if not p.is_file():
        raise ConfigError(f"config file not found: {p}")
    try:
        cfg = yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        raise ConfigError(f"config is not valid YAML: {str(e)[:120]}")
    if not isinstance(cfg, dict):
        raise ConfigError("config must be a mapping")
    for key in ("seed", "as_of", "notes", "dates", "policy", "hygiene", "review", "budget", "evals", "limits"):
        if key not in cfg:
            raise ConfigError(f"config is missing {key}")
    return cfg


def as_of(cfg):
    v = cfg["as_of"]
    return v if isinstance(v, date) else date.fromisoformat(str(v))
