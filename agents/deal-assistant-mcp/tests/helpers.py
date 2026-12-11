"""Shared test helpers: a service per caller on the real data with its own state folder."""
import json
import shutil
from pathlib import Path

from dealassist.config import data_dir, load_config, notes_path
from dealassist.data import load_dataset
from dealassist.server import build_server
from dealassist.service import DealService, Refusal

CFG = load_config()
DS = load_dataset(data_dir(CFG), notes_path(CFG))
BUILD = Path(__file__).resolve().parents[1]


def service(caller, state, cfg=None, ds=None):
    return DealService(cfg or CFG, ds or DS, caller, Path(state))


def refusal(svc, tool, args=None):
    """The Refusal raised by a call, or None when the call succeeded."""
    try:
        svc.call(tool, args or {})
    except Refusal as r:
        return r
    return None


def deals_of(owner_ids, outcome=None):
    return [d for d in DS.deals.values() if d["owner_ae_id"] in owner_ids and (outcome is None or d["outcome"] == outcome)]


def team_of(manager_id):
    return {r for r, v in DS.reps.items() if v["manager_id"] == manager_id and v["role"] == "Account Executive"}


def copy_data(dst):
    """A private copy of the shared CSV files that a test may damage."""
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    for p in data_dir(CFG).glob("*.csv"):
        shutil.copy(p, dst / p.name)
    return dst


def tool_json(result):
    return json.loads(result.content[0].text)
