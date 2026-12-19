import csv
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from salesplan import config  # noqa: E402

ROOT = config.find_root()
DATA = os.path.join(ROOT, "data", "out")
FILES = ["deals.csv", "accounts.csv", "customers.csv", "reps.csv", "segments.csv"]


def copy_data(dst):
    os.makedirs(dst, exist_ok=True)
    for f in FILES:
        shutil.copy(os.path.join(DATA, f), os.path.join(dst, f))
    return str(dst)


def read(path):
    with open(path, newline="") as f:
        rd = csv.DictReader(f)
        return list(rd), rd.fieldnames


def write(path, rows, cols):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def edit(dst, name, fn):
    rows, cols = read(os.path.join(dst, name))
    out = fn(rows)
    rows = rows if out is None else out
    write(os.path.join(dst, name), rows, cols)
