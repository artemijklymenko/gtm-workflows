"""Generate inputs/channel_spend_monthly.csv with its own seed, and the answer key of what was planted.

Spend follows deal volumes by source: a fixed monthly part plus a cost per opportunity, with noise.
The pipeline reads only the CSV. The key in answer/ is for the validation report.
"""
import csv
import random
from pathlib import Path

from . import cal
from .load import InputError


def _opps_by_source_month(deals_csv, cfg):
    counts = {}
    if not Path(deals_csv).is_file():
        raise InputError("Input file not found: deals.csv. The pack cannot be built without it.")
    with open(deals_csv, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["cohort"] != cfg["population"]["cohort"] or r["source"] not in cfg["population"]["new_business_sources"]:
                continue
            key = (r["source"], r["created_date"][:7] + "-01")
            counts[key] = counts.get(key, 0) + 1
    return counts


def generate(root, build_dir, cfg):
    rng = random.Random(cfg["seed"])
    opps = _opps_by_source_month(Path(root) / "data" / "out" / "deals.csv", cfg)
    months = cal.months_between(cfg["window_start"], cfg["window_end"])
    gen = cfg["spend_generation"]
    rows = []
    for s in cfg["population"]["new_business_sources"]:
        for m in months:
            base = gen[s]["fixed"] + gen[s]["per_opportunity"] * opps.get((s, m.isoformat()), 0)
            value = base * (1 + gen["noise"] * (2 * rng.random() - 1))
            rows.append([m.isoformat(), s, int(round(value, -1))])
    plants = []

    def find(source, month):
        return next(r for r in rows if r[1] == source and r[0] == month)

    # 1. a missing source-month inside the matured window
    rows.remove(find("partner", "2026-03-01"))
    plants.append(("missing_row", "partner", "2026-03-01", "row removed"))
    # 2. an exact duplicate
    rows.append(list(find("inbound", "2026-01-01")))
    plants.append(("exact_duplicate", "inbound", "2026-01-01", "row repeated with the same value"))
    # 3. a duplicate with a different value
    other = list(find("outbound_sdr", "2026-02-01"))
    other[2] = int(round(other[2] * 1.08, -1))
    rows.append(other)
    plants.append(("conflicting_duplicate", "outbound_sdr", "2026-02-01", "second row with a value 8 percent higher"))
    # 4. a non-numeric value
    find("partner", "2026-09-01")[2] = "n/a"
    plants.append(("not_a_number", "partner", "2026-09-01", "spend written as n/a"))
    # 5. a negative value (a reversal booked as a row)
    r = find("inbound", "2026-08-01")
    r[2] = -r[2]
    plants.append(("negative", "inbound", "2026-08-01", "spend sign reversed"))

    inputs = Path(build_dir) / "inputs"
    answer = Path(build_dir) / "answer"
    inputs.mkdir(parents=True, exist_ok=True)
    answer.mkdir(parents=True, exist_ok=True)
    with open(inputs / "channel_spend_monthly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["month", "source", "spend_eur"])
        w.writerows(rows)
    with open(answer / "planted_spend_problems.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["kind", "source", "month", "detail"])
        w.writerows(plants)
    return rows, plants
