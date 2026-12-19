"""Load the tables the pack reads into an in-memory SQLite database and run one SQL file against them.

The SQL files in sql/ restate the metric definitions as warehouse-style SQL. This module is only a
small loader and runner for them. The pack itself does not use it.
"""
import csv
import sqlite3
from pathlib import Path

from .config import BUILD_DIR, find_root

SQL_DIR = BUILD_DIR / "sql"
BASE_FILE = "00_base.sql"
REAL = {"amount_eur", "annual_quota_eur", "spend_eur"}
INTEGER = {"change_seq"}


def _value(column, text):
    text = (text or "").strip()
    if text == "":
        return None
    if column in REAL:
        try:
            return float(text)
        except ValueError:
            return None  # a value that is not a number is empty, as a typed warehouse column would hold it
    if column in INTEGER:
        return int(text)
    return text


def _load_table(con, name, path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames
        kinds = ["REAL" if c in REAL else "INTEGER" if c in INTEGER else "TEXT" for c in columns]
        con.execute("CREATE TABLE %s (%s)" % (name, ", ".join("%s %s" % (c, k) for c, k in zip(columns, kinds))))
        rows = [[_value(c, r[c]) for c in columns] for r in reader]
    con.executemany("INSERT INTO %s VALUES (%s)" % (name, ", ".join("?" for _ in columns)), rows)


def connect(root=None, build_dir=None):
    """An in-memory database holding deals, deal_stage_history, reps and channel_spend, with the base views created."""
    root = Path(root) if root else find_root(BUILD_DIR)
    build_dir = Path(build_dir) if build_dir else BUILD_DIR
    con = sqlite3.connect(":memory:")
    data = root / "data" / "out"
    _load_table(con, "deals", data / "deals.csv")
    _load_table(con, "deal_stage_history", data / "deal_stage_history.csv")
    _load_table(con, "reps", data / "reps.csv")
    _load_table(con, "channel_spend", build_dir / "inputs" / "channel_spend_monthly.csv")
    con.executescript((build_dir / "sql" / BASE_FILE).read_text(encoding="utf-8"))
    return con


def run_file(con, name):
    """Run one metric file. Returns (column names, rows)."""
    path = SQL_DIR / (name if name.endswith(".sql") else name + ".sql")
    if not path.is_file():
        raise FileNotFoundError("No SQL file called %s. Available: %s" % (name, ", ".join(metric_files())))
    cur = con.execute(path.read_text(encoding="utf-8"))
    return [c[0] for c in cur.description], cur.fetchall()


def metric_files():
    return sorted(p.name for p in SQL_DIR.glob("*.sql") if p.name != BASE_FILE)
