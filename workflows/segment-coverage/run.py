"""One command regenerates everything: python workflows/segment-coverage/run.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from segcov import charts, pipeline, report  # noqa: E402


def main():
    """Run the model, write charts and the two reports."""
    res = pipeline.run_all(os.path.join(HERE, "config.yaml"), select_bar=True)
    bc = res["bar_choice"]
    if abs(bc["bar"] - bc["config_bar"]) > 1e-9:
        sys.exit("The bar-selection rule picks %s but config.yaml says %s. Set evidence.bar_probability to the rule's value and rerun."
                 % (bc["bar"], bc["config_bar"]))
    sc = res["segment_bar_choice"]
    if abs(sc["bar"] - sc["config_bar"]) > 1e-9:
        sys.exit("The segment bar-selection rule picks %s but config.yaml says sunset.win_rate_probability %s. Set it to the rule's value and rerun."
                 % (sc["bar"], sc["config_bar"]))
    out = os.path.join(HERE, "reports")
    os.makedirs(os.path.join(out, "charts"), exist_ok=True)
    charts.make_all(res, os.path.join(out, "charts"))
    with open(os.path.join(out, "PERFORMANCE_TABLES.md"), "w") as f:
        f.write(report.tables_md(res))
    with open(os.path.join(out, "SHRINKAGE_NOTE.md"), "w") as f:
        f.write(report.shrinkage_note_md(res))
    with open(os.path.join(out, "COVERAGE_MEMO.md"), "w") as f:
        f.write(report.memo_md(res))
    c = res["result"]
    print("closed deals:", len(res["analysis"]["closed"]), "| company win rate: %.1f%%" % (100 * res["analysis"]["company_rate"]))
    print("bar chosen by the rule:", bc["bar"], "| chance flags per run:", {r["bar"]: round(r["mean"], 2) for r in bc["rows"]})
    print("segment bar chosen by the rule:", sc["bar"], "| chance segment flags per run:", {r["bar"]: round(r["mean"], 2) for r in sc["rows"]})
    print("slot changes:", len(c["changes"]), "| unresolved supported drops:", len(c["unresolved"]))
    print("sunset candidates:", [s for s, r in res["scorecard"].items() if r["status"] == "sunset_candidate"],
          "| leads:", [s for s, r in res["scorecard"].items() if r["status"] == "lead"])
    print("wrote", os.path.join(out, "COVERAGE_MEMO.md"), "and PERFORMANCE_TABLES.md")


if __name__ == "__main__":
    main()
