"""One command rebuilds every output: python workflows/annual-sales-plan/run.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from salesplan import charts, checks, config, outputs, pipeline, readme, report  # noqa: E402


def build_texts(cfg, data_dir=None):
    """Return (result, {relative path: text}) without touching disk."""
    res = pipeline.run(cfg, data_dir)
    files = {"out/" + k: v for k, v in outputs.all_csv(res).items()}
    files["reports/PLAN_MEMO.md"] = report.memo_md(res)
    files["reports/ASSUMPTIONS.md"] = report.assumptions_md(res)
    files["README.md"] = readme.readme_md(res, files)
    files["notes/DETAIL.md"] = readme.detail_md(res, files)
    return res, files


def main(data_dir=None, config_path=None, write=True):
    try:
        cfg = config.load(config_path)
        res, files = build_texts(cfg, data_dir)
        _, again = build_texts(config.load(config_path), data_dir)
    except config.PlanError as e:
        print("Plan not built: %s" % e)
        return 2
    results = checks.run_checks(res)
    same = files == again
    results.append({"check": "The plan regenerates identically", "passed": same,
                    "detail": "two full runs, %d files compared" % len(files)})
    files["reports/CHECKS.md"] = report.checks_md(res, results)
    failed = [r for r in results if not r["passed"]]
    if write:
        if failed:
            # a plan that fails its own checks is not written, only the checks page is
            files = {"reports/CHECKS.md": files["reports/CHECKS.md"]}
        for rel, text in files.items():
            path = os.path.join(HERE, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", newline="") as f:
                f.write(text)
        if not failed:
            charts.make_all(res, os.path.join(HERE, "reports", "charts"))
    for r in failed:
        print("CHECK FAILED: %s (%s)" % (r["check"], r["detail"]))
    f = report.facts(res)
    nq = len(res["data"]["quarantine"])
    print("rows quarantined: %d%s" % (nq, " (see out/quarantine.csv)" if nq else ""))
    print("baseline bookings EUR %d | target EUR %d | capacity with hires EUR %d | shortfall EUR %d"
          % (round(f["baseline"]), f["target"], round(f["cap_hires"]), round(f["shortfall"])))
    print("hires planned %d (gap alone calls for %d) | moves %d of %d accounts | quota total EUR %d"
          % (f["n_hires"], f["gap_hires"], f["moves"], f["accounts"], f["quota_total"]))
    print("checks passed: %d of %d" % (sum(1 for r in results if r["passed"]), len(results)))
    if write and not failed:
        print("wrote %d files" % len(files))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
