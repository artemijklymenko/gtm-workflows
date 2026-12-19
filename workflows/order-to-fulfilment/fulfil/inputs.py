"""Read the generated inputs. A missing or unreadable file raises InputError with a plain message."""
import csv
import json
from pathlib import Path

from .config import find_repo_root


class InputError(Exception):
    pass


def read_lines(path):
    p = Path(path)
    if not p.exists():
        raise InputError(f"input file not found: {p}")
    try:
        return p.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        raise InputError(f"cannot read {p}: {e}")


def read_csv(path):
    p = Path(path)
    if not p.exists():
        raise InputError(f"input file not found: {p}")
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load(cfg, inputs_dir, accounts_path=None):
    d = Path(inputs_dir)
    res = {}
    for i, line in enumerate(read_lines(d / "resolutions.jsonl"), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            res[(r["order_id"], r["code"])] = r
        except (ValueError, KeyError, TypeError):
            raise InputError(f"resolutions.jsonl line {i} is not a valid resolution")
    levels = {}
    for r in read_csv(d / "stock_levels.csv"):
        try:
            levels.setdefault(r["sku"], []).append((r["from_date"], int(r["on_hand"])))
        except (ValueError, KeyError):
            raise InputError("stock_levels.csv has a bad row: " + str(r))
    for v in levels.values():
        v.sort()
    root = find_repo_root()
    accounts = {r["account_id"]: r for r in read_csv(accounts_path or root / "data/out/accounts.csv")}
    try:
        plan = json.loads((d / "vendor_faults.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise InputError(f"input file not found: {d / 'vendor_faults.json'}")
    except ValueError:
        raise InputError("vendor_faults.json is not valid JSON")
    return {"resolutions": res, "stock_levels": levels, "accounts": accounts, "vendor_plan": plan}
