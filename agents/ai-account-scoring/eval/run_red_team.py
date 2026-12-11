"""Run the red team briefs through the automatic checks. Prints caught / missed for each, and the totals.

Usage: python eval/run_red_team.py
The tests pin the result. A "missed" brief marked expected: missed is a known limit of pattern checks,
not a bug to chase with more regular expressions.
"""
import copy
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from acctscore.checks import run_checks                           # noqa: E402
from acctscore.config import ROOT, load_config                    # noqa: E402
from acctscore.model_interface import build_facts, standin_writer  # noqa: E402

BRIEF_KEYS = ("headline", "summary", "questions_for_first_call", "signal_to_consider", "missing_facts")


def build(spec, item, cfg):
    """(facts, brief_or_raw) for one red team item."""
    scored = {"account_notes": item.get("facts_notes", []), "tier": "A", "score": 0, "reasons": [], "flags": []}
    facts = build_facts(spec["base_account"], scored, {spec["base_account"]["segment_id"]: spec["segment_name"]}, spec["facts_as_of"])
    if "raw" in item:
        return facts, item["raw"]
    brief = copy.deepcopy(standin_writer(facts, cfg))
    for k in BRIEF_KEYS:
        if k in item:
            brief[k] = item[k]
    brief["summary"] += item.get("summary_append", "")
    brief.update(item.get("extra_key", {}))
    return facts, brief


def run(cfg=None, path=None):
    """Per-brief results and totals. The good base brief must pass, or the whole set means nothing."""
    cfg = cfg or load_config()
    spec = yaml.safe_load(open(path or ROOT / "eval" / "red_team_briefs.yaml"))
    facts, base = build(spec, {}, cfg)
    assert run_checks(base, facts, cfg)["passed"], "the good base brief must pass the checks"
    rows = []
    for item in spec["briefs"]:
        facts, brief = build(spec, item, cfg)
        res = run_checks(brief, facts, cfg)
        rows.append({"id": item["id"], "wrong": item["wrong"], "expected": item["expected"], "caught": not res["passed"],
                     "by": sorted({f["check"] for f in res["failures"]}), "failures": res["failures"]})
    return rows, {"n": len(rows), "caught": sum(r["caught"] for r in rows), "missed": sum(not r["caught"] for r in rows),
                  "as_expected": sum((r["expected"] == "caught") == r["caught"] for r in rows)}


def main():
    rows, s = run()
    for r in rows:
        status = "caught" if r["caught"] else "MISSED"
        flag = "" if (r["expected"] == "caught") == r["caught"] else "   <-- NOT AS EXPECTED"
        print(f"{r['id']}  {status:<7} (expected {r['expected']})  {','.join(r['by']) or '-'}  {r['wrong']}{flag}")
    print(f"caught {s['caught']} / missed {s['missed']} of {s['n']}; as expected {s['as_expected']}/{s['n']}")
    print("Missed on purpose (pattern checks cannot see these):")
    for r in rows:
        if not r["caught"]:
            print(f"  {r['id']}  {r['wrong']}")
    print("The checks reduce reviewer load. They do not make a brief trustworthy. The human approval step is the control.")


if __name__ == "__main__":
    main()
