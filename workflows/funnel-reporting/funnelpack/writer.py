"""Write the pack and its companions. Nothing is written if a check fails."""
import csv
import os
from pathlib import Path

from . import charts, checks, cohorts, dictionary, funnel, metrics
from .facts import ConsistencyError
from .pack import Pack


def write_all(ds, build_dir, quiet=True):
    """Build the pack, check it, then write the files. Returns the Pack."""
    build_dir = Path(build_dir)
    pack = Pack(ds)
    md = pack.build()
    fails = checks.run_checks(pack) + checks.check_text(pack, md)
    if fails:
        raise ConsistencyError("The pack was not written. Failed checks: " + " | ".join(fails))
    reports = build_dir / "reports"
    (reports / "charts").mkdir(parents=True, exist_ok=True)
    (build_dir / "out").mkdir(parents=True, exist_ok=True)
    name = "FUNNEL_PACK_%s.md" % ds.pack_date
    (reports / name).write_text(md, encoding="utf-8")
    (reports / "METRIC_DICTIONARY.md").write_text(dictionary.render(dictionary.load_dictionary()) + "\n", encoding="utf-8")
    (build_dir / "out" / "pack_facts.json").write_text(pack.f.to_json(), encoding="utf-8")
    with open(build_dir / "out" / "quarantine.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["file", "row", "key", "reason"])
        for q in sorted(ds.quarantined, key=lambda q: (q.file, q.row, q.key, q.reason)):
            w.writerow([q.file, q.row, q.key, q.reason])
    ctx = ds.ctx
    won = funnel.won_row(ctx, ctx.mature)["reached"]
    months = "%s to %s" % (ctx.mature[0].strftime("%Y-%m"), ctx.mature[-1].strftime("%Y-%m"))
    charts.stage_funnel(pack.t["funnel"], won, reports / "charts" / "stage_funnel.png", months)
    charts.cohort_heat(pack.t["cohort"], ctx.maturity_days, reports / "charts" / "cohort_heat.png")
    charts.naive_vs_matured(pack.t["cohort"], pack.t["win_rate_pooled"].value, reports / "charts" / "naive_vs_matured.png")
    return pack
