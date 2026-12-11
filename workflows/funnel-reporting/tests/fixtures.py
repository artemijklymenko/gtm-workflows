"""Small hand-made deals for tests."""
import csv
import datetime as dt

from funnelpack.config import load_config
from funnelpack.context import Context
from funnelpack.load import Deal, Move, STAGES, WON, LOST

CFG = load_config()
REPS = {"R04": {"name": "AE one", "role": "Account Executive", "quota": 400000.0},
        "R05": {"name": "AE two", "role": "Account Executive", "quota": 400000.0},
        "R01": {"name": "VP", "role": "VP Sales", "quota": None}}


def d(s):
    return dt.date.fromisoformat(s)


def mk(deal_id, created, outcome="open", stage_path=None, close=None, amount=10000.0, source="inbound",
       segment="LOG_MM", owner="R04", cohort="in_window", days_between=10, creation_amount=None):
    """Build a deal whose history walks `stage_path` (stage names), 10 days apart, ending as the outcome says."""
    created_d = d(created)
    path = list(stage_path or ["Discovery"])
    t = dt.datetime.combine(created_d, dt.time(9, 0))
    moves, prev = [], ""
    for i, st in enumerate(path):
        moves.append(Move(i + 1, prev, st, t + dt.timedelta(days=days_between * i), creation_amount if (i == 0 and creation_amount) else amount))
        prev = st
    final = path[-1] if outcome == "open" else (WON if outcome == "won" else LOST)
    if outcome != "open" and path[-1] != final:
        moves.append(Move(len(moves) + 1, prev, final, t + dt.timedelta(days=days_between * len(path)), amount))
    close_d = d(close) if close else None
    deal = Deal(deal_id, "A1", owner, segment, source, cohort, created_d, amount, final, close_d, outcome, moves)
    return deal


def ctx_for(deals, cfg=None, reps=None, spend=None):
    return Context(cfg or CFG, deals, reps or REPS, spend=spend)


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
