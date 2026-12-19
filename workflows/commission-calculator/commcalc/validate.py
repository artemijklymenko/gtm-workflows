"""Validation: the second implementation against the main code, and the planted problems against what the run did.

This is the only module that reads the answer key."""
import csv
import importlib.util
from decimal import Decimal

from .common import dec


def load_oracle(build):
    spec = importlib.util.spec_from_file_location("commcalc_oracle", build / "tests" / "oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main_keys(res):
    out = {}
    for x in res.ledger.lines:
        tok = x["token"]
        if x["kind"] == "dispute":
            tok = "DSP:DSP-" + x["line_id"].rsplit("-DSP-", 1)[1]
        k = (x["period"], x["rep_id"], x["deal_id"], tok, x["kind"])
        out[k] = out.get(k, Decimal(0)) + dec(x["amount_eur"])
    return out


def compare(res, build, root):
    oracle = load_oracle(build)
    other, quarantined = oracle.compute(root, build)
    other = {k: Decimal(v.numerator) / Decimal(v.denominator) for k, v in other.items() if v != 0}
    mine = {k: v for k, v in main_keys(res).items() if v != 0}
    both = set(mine) & set(other)
    differ = [k for k in both if mine[k] != other[k]]
    return {"main": len(mine), "oracle": len(other), "agree": len(both) - len(differ), "differ": sorted(differ), "only_main": sorted(set(mine) - set(other)),
            "only_oracle": sorted(set(other) - set(mine)), "quarantined": len(quarantined),
            "reps_months": len({(k[0], k[1]) for k in mine})}


def planted_checks(res):
    L = res.ledger.lines

    def lines(**m):
        return [x for x in L if all(x[k] == v for k, v in m.items())]

    def exc(key, text):
        return any(e["key"] == key and text in e["reason"] for e in res.exceptions)

    disputes = {d["dispute_id"]: d for d in res.disputes}
    checks = {
        "X0001": lambda: ({x["period"] for x in lines(deal_id="X0001", rep_id="R05")} == {"2026-03"} and {x["quarter"] for x in lines(deal_id="X0001", rep_id="R05")} == {"2026Q1"}),
        "X0002": lambda: {x["quarter"] for x in lines(deal_id="X0002", rep_id="R05")} == {"2026Q2"},
        "X0003": lambda: exc("X0003", "amount is zero") and not lines(deal_id="X0003"),
        "X0004": lambda: exc("X0004", "amount is blank") and not lines(deal_id="X0004"),
        "X0005": lambda: exc("X0005", "no owner") and not lines(deal_id="X0005"),
        "X0006": lambda: exc("X0006", "no SDR id") and not [x for x in lines(deal_id="X0006") if x["role"] == "SDR"],
        "X0007": lambda: [x["token"] for x in lines(deal_id="X0007")] == ["MGR"],
        "X0008": lambda: {x["plan_version"] for x in lines(deal_id="X0008")} == {"v1"},
        "X0009": lambda: {x["plan_version"] for x in lines(deal_id="X0009")} == {"v2"},
        "X0010": lambda: not lines(rep_id="R91", period="2026-07", token="RAMP") and bool(lines(deal_id="X0010")),
        "X0011": lambda: lines(deal_id="X0011", rep_id="R91")[0]["quota_eur"] == "50000.00",
        "X0012": lambda: [x["token"] for x in lines(deal_id="X0012", rep_id="R91")] == ["EXP"],
        "X0013": lambda: exc("X0013", "is not an SDR") and not [x for x in lines(deal_id="X0013", kind="earn") if x["role"] == "SDR"],
        "X0015": lambda: exc("X0015", "conflicting duplicate") and not lines(deal_id="X0015"),
        "X0016": lambda: exc("X0016", "not a number") and not lines(deal_id="X0016"),
        "X0017": lambda: exc("X0017", "not a valid date") and not lines(deal_id="X0017"),
        "X0022": lambda: exc("X0022", "before the owner") and not lines(deal_id="X0022"),
        "X0023": lambda: exc("X0023", "after the as-of") and not lines(deal_id="X0023"),
        "X0024": lambda: len(lines(deal_id="X0024", token="QUAL")) == 1 and bool(lines(deal_id="X0024", token="SDR")),
        "X0025": lambda: lines(deal_id="X0025", rep_id="R06")[0]["basis_eur"] == "4500",
        "C01": lambda: bool([x for x in lines(period="2026-05") if x["line_id"].endswith("-ADJ-C01")]),
        "C02": lambda: bool([x for x in lines(period="2026-08") if x["line_id"].endswith("-ADJ-C02")]),
        "C03": lambda: bool([x for x in lines(period="2026-09", kind="clawback")]),
        "C04": lambda: exc("C04", "does not exist"),
        "DSP-01": lambda: disputes["DSP-01"]["status"] == "applied",
        "DSP-02": lambda: disputes["DSP-02"]["status"] == "rejected" and not disputes["DSP-02"]["adjustment_line_id"],
        "DSP-03": lambda: disputes["DSP-03"]["status"] == "applied",
        "DSP-04": lambda: disputes["DSP-04"]["status"] == "applied",
        "DSP-05": lambda: disputes["DSP-05"]["status"] == "invalid",
        "DSP-06": lambda: disputes["DSP-06"]["status"] == "invalid",
    }
    return checks


def run_planted(res, build):
    rows = list(csv.DictReader(open(build / "answer" / "planted.csv", newline="", encoding="utf-8")))
    checks = planted_checks(res)
    out = []
    for r in rows:
        key = r["key"]
        if key in checks:
            ok = bool(checks[key]())
        elif r["case"] == "exact duplicate":
            ok = any(e["key"] == key and "exact duplicate" in e["reason"] for e in res.exceptions)
        elif r["case"] == "large deal":
            ids = [k for k in key.split(",") if k]
            ok = all(any(x["deal_id"] == k and x["needs_review"] == "true" for x in res.ledger.lines) and k not in res.ctx.approvals for k in ids)
        else:
            ok = None
        out.append({**r, "found": ok})
    return out


def write_validation(res, build, root):
    cmp = compare(res, build, root)
    planted = run_planted(res, build)
    ok = sum(1 for p in planted if p["found"])
    unchecked = [p for p in planted if p["found"] is None]
    lines = ["# Validation", "",
             "Two checks. The first compares the calculation with a second, separately written implementation. The second compares what the run did with the list of problems planted in the generated inputs.", "",
             "## 1. Second implementation", "",
             "`tests/oracle.py` was written from `PLAN.md`, not from the calculation code. It shares no module with the main code, does its sums with exact fractions, "
             "and holds the plan numbers as plain constants. `tests/test_oracle.py` runs it on every test run. It computes tier slices, expansion, multi-year bonus, SDR and manager lines, "
             "Qualified payments, ramp top-ups, the amount correction and re-assignment adjustments, clawbacks and dispute lines.", "",
             f"- Lines compared (one per rep, month, deal, line type): {cmp['main']} in the main code, {cmp['oracle']} in the second implementation.",
             f"- Lines that agree to the cent: {cmp['agree']}.",
             f"- Lines that differ: {len(cmp['differ'])}. Lines only in the main code: {len(cmp['only_main'])}. Lines only in the second implementation: {len(cmp['only_oracle'])}.",
             f"- Rep-and-month statements covered: {cmp['reps_months']}.", "",
             "What the second implementation does not cover:", "",
             "- A misreading of the plan that both versions share. Both were written by the same author. Examples: slicing a deal at the tier lines instead of paying the whole deal at one rate, "
             "paying at the close date's plan version, counting expansion toward attainment, freezing attainment after a clawback, freezing the position on an amount correction.",
             "- Payment timing, payroll, accrual and statement text. These are checked by reconciliation arithmetic and by tests that read the files, not by the second implementation.",
             "- The cleaning of malformed rows is written twice, but from the same list of rules in the design page.", "",
             "## 2. Planted problems", "",
             f"The generated inputs hold {len(planted)} planted cases (answer key in `answer/planted.csv`, never read by the pipeline). The run handled {ok} as planted"
             + (f", and {len(unchecked)} have no automatic check" if unchecked else "") + ".", "",
             "| Case | Key | Expected | Handled as planted |", "|---|---|---|---|"]
    for p in planted:
        found = "yes" if p["found"] else ("no" if p["found"] is False else "not checked")
        lines.append(f"| {p['planted']} | {p['key']} | {p['expected']} | {found} |")
    lines += ["", "The planted cases are few and clean on purpose. They show that each rule fires. They say nothing about how the rules would do on messy real exports.", ""]
    (build / "notes/VALIDATION.md").write_text("\n".join(lines), encoding="utf-8")
    return cmp, planted
