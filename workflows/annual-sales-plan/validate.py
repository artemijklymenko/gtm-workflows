"""Numbers behind notes/VALIDATION.md. Run: python workflows/annual-sales-plan/validate.py

Reads the shared CSVs and the plan's own outputs. Does not read the planted-pattern notes.
Writes reports/validation_numbers.csv.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from salesplan import config, pipeline  # noqa: E402


def main():
    cfg = config.load()
    res = pipeline.run(cfg)
    data, base, t = res["data"], res["base"], res["territory"]
    nb = set(cfg["baseline"]["new_business_sources"])
    rows = []

    def add(k, v, note=""):
        rows.append((k, v, note))

    cut = base["cutoff"]
    mat = [d for d in data["deals"] if d["cohort"] == "in_window" and d["created"] <= cut and d["source"] in nb]
    won = sum(1 for d in mat if d["outcome"] == "won")
    lost = sum(1 for d in mat if d["outcome"] == "lost")
    opn = sum(1 for d in mat if d["outcome"] == "open")
    add("matured_new_business_won", won)
    add("matured_new_business_lost", lost)
    add("matured_new_business_open", opn)
    add("win_rate_closed_only", "%.4f" % (won / (won + lost)), "the rate the plan uses")
    add("win_rate_open_counted_as_lost", "%.4f" % (won / (won + lost + opn)), "lower bound if every old open deal is a stall")
    hc = base["segments"]["HC_MM"]
    add("hc_mm_won_deals", hc["won_deals"])
    add("hc_mm_target_share", "%.2f" % cfg["target"]["segment_share"]["HC_MM"])
    add("hc_mm_hires_planned", sum(1 for h in res["hires"] if h["segment"] == "HC_MM"))
    le = [d for d in data["deals"] if d["outcome"] == "won" and d["segment"] == "LOG_ENT" and d["cohort"] != "legacy_customer"
          and cfg["window_start"] <= d["closed"] <= cfg["as_of"]]
    by = {}
    for d in le:
        by[d["owner"]] = by.get(d["owner"], 0) + d["amount"]
    tot = sum(by.values())
    add("log_ent_bookings_total_eur", round(tot))
    add("log_ent_bookings_share_r09", "%.3f" % (by.get("R09", 0) / tot))
    add("log_ent_bookings_share_r05", "%.3f" % (by.get("R05", 0) / tot))
    moved_out_r09 = [m for m in t["moves"] if m["from"] == "R09" and m["segment"] == "LOG_ENT"]
    add("moves_out_of_r09_log_ent", len(moved_out_r09))
    add("potential_moved_out_of_r09_log_ent_eur", round(sum(m["potential"] for m in moved_out_r09)))
    to = {}
    for m in moved_out_r09:
        to[m["to"]] = to.get(m["to"], 0) + m["potential"]
    for k in sorted(to):
        add("r09_log_ent_potential_moved_to_" + k, round(to[k]))
    add("overflow_share_of_baseline_bookings", "%.3f" % (sum(d["amount"] for d in data["deals"] if d["outcome"] == "won" and d["cohort"] != "legacy_customer"
        and cfg["window_start"] <= d["closed"] <= cfg["as_of"] and d["segment"] not in data["aes"][d["owner"]]["segments"]) / base["total_bookings"]))
    # quarter-end closing: share of bookings closed in the last month of a quarter
    wonall = [d for d in data["deals"] if d["outcome"] == "won" and d["cohort"] != "legacy_customer" and cfg["window_start"] <= d["closed"] <= cfg["as_of"]]
    last = sum(d["amount"] for d in wonall if d["closed"].month % 3 == 0)
    add("share_of_bookings_closed_in_last_month_of_quarter", "%.3f" % (last / base["total_bookings"]), "an even spread would be 0.333")
    out = os.path.join(HERE, "reports", "validation_numbers.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["measure", "value", "note"])
        w.writerows(rows)
    for r in rows:
        print(*r)


if __name__ == "__main__":
    main()
