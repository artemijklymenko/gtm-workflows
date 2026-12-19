"""The SQL versions of the metric definitions must give what the Python pack gives, on the committed data."""
import datetime as dt
import re
import sqlite3
import subprocess
import sys

import pytest
import yaml
from funnelpack import cal, config, dataset, metrics, sqlrun
from funnelpack.load import STAGES, WON

B = config.BUILD_DIR
ROOT = config.find_root(B)
CFG = config.load_config()

# Metrics of the dictionary that are written in SQL, by file. Every dictionary metric is in one file.
COVERED = {
    "01_maturity_age": ["maturity_age_days"],
    "02_opportunities_and_pipeline": ["opportunities_created", "pipeline_created"],
    "03_source_mix": ["source_mix"],
    "04_win_rate": ["win_rate_count", "win_rate_value"],
    "05_cohort_won_share": ["cohort_won_share"],
    "06_stage_conversion": ["stage_conversion"],
    "07_time_in_stage": ["time_in_stage_days"],
    "08_stage_moves_out_of_order": ["stage_moves_out_of_order"],
    "09_deal_size_and_cycle": ["average_deal_size", "sales_cycle_days"],
    "10_sales_velocity": ["sales_velocity"],
    "11_pipeline_coverage": ["pipeline_coverage"],
    "12_channel_economics": ["cost_per_opportunity", "cost_per_won_deal", "payback_months"],
}
NOT_IN_SQL = {}  # metric -> reason. Empty: every metric in metrics.yaml is expressed in SQL.


@pytest.fixture(scope="module")
def con():
    c = sqlrun.connect()
    yield c
    c.close()


@pytest.fixture(scope="module")
def ctx():
    return dataset.build(ROOT, B, CFG).ctx


def rows(con, name):
    cols, data = sqlrun.run_file(con, name)
    return [dict(zip(cols, r)) for r in data]


def approx(a, b):
    assert a == pytest.approx(b, rel=1e-9, abs=1e-9), (a, b)


def periods(ctx):
    return {"current": ctx.periods()[0], "prior": ctx.periods()[1]}


# ---- coverage of the dictionary
def test_every_metric_is_in_sql_or_listed_as_left_out():
    names = [m["name"] for m in yaml.safe_load((B / "metrics.yaml").read_text())["metrics"]]
    covered = [n for ns in COVERED.values() for n in ns]
    assert sorted(covered + list(NOT_IN_SQL)) == sorted(names)
    assert len(covered) == len(set(covered))


def test_each_sql_file_is_listed_and_starts_with_a_comment_block():
    files = sorted(p.stem for p in (B / "sql").glob("*.sql") if p.name != sqlrun.BASE_FILE)
    assert files == sorted(COVERED)
    for p in (B / "sql").glob("*.sql"):
        text = p.read_text()
        assert text.startswith("-- "), p.name
        if p.name == sqlrun.BASE_FILE:
            continue
        comment = "\n".join(l for l in text.splitlines() if l.startswith("--"))
        for word in ("Definition:", "Grain:", "Reads:"):
            assert word in comment, (p.name, word)


def test_sql_files_use_no_sqlite_only_functions():
    banned = re.compile(r"\b(strftime|ifnull|glob|pragma|group_concat|date\()", re.I)
    for p in (B / "sql").glob("*.sql"):
        body = "\n".join(l for l in p.read_text().splitlines() if not l.startswith("--"))
        assert not banned.search(body), p.name


def test_params_match_the_python_configuration(con, ctx):
    cur = con.execute("SELECT * FROM params").fetchone()
    names = [c[0] for c in con.execute("SELECT * FROM params").description]
    v = dict(zip(names, cur))
    (cs, ce), (ps, pe) = ctx.periods()
    q0, q1 = cal.quarter_after(ctx.as_of)
    assert v["as_of"] == CFG["as_of"].isoformat() and v["window_start"] == CFG["window_start"].isoformat()
    assert (v["cur_start"], v["cur_end"], v["prior_start"], v["prior_end"]) == (cs.isoformat(), ce.isoformat(), ps.isoformat(), pe.isoformat())
    assert (v["next_q_start"], v["next_q_end"]) == (q0.isoformat(), q1.isoformat())
    assert v["maturity_pct_num"] / v["maturity_pct_den"] == CFG["maturity"]["percentile"]
    assert v["maturity_floor_days"] == CFG["maturity"]["floor_days"]
    assert v["gross_margin"] == CFG["economics"]["gross_margin"]
    assert v["quarters_per_year"] == CFG["coverage"]["quarters_per_year"]


# ---- one test per metric file
def test_maturity_age(con, ctx):
    assert rows(con, "01_maturity_age") == [{"maturity_age_days": ctx.maturity_days}]


def test_opportunities_and_pipeline(con, ctx):
    for r in rows(con, "02_opportunities_and_pipeline"):
        s, e = periods(ctx)[r["period"]]
        assert r["opportunities_created"] == metrics.opportunities_created(ctx, s, e)
        approx(r["pipeline_created_eur"], metrics.pipeline_created(ctx, s, e))


def test_source_mix(con, ctx):
    got = rows(con, "03_source_mix")
    assert len(got) == 6
    for r in got:
        s, e = periods(ctx)[r["period"]]
        want = metrics.source_mix(ctx, s, e)[r["source"]]
        assert r["opportunities"] == want.num
        approx(r["share"], want.value)


def test_win_rates_by_mature_month(con, ctx):
    got = rows(con, "04_win_rate")
    assert [r["creation_month"] for r in got] == [m.isoformat() for m in ctx.mature]
    for r, m in zip(got, ctx.mature):
        c = metrics.win_rate_count(ctx, [m])
        v = metrics.win_rate_value(ctx, [m])
        assert (r["deals_won"], r["deals_created"]) == (c.num, c.den)
        approx(r["win_rate_count"], c.value)
        approx(r["amount_won_eur"], v.num)
        approx(r["amount_created_eur"], v.den)
        approx(r["win_rate_value"], v.value)


def test_pooled_win_rates_from_the_sql_rows(con, ctx):
    got = rows(con, "04_win_rate")
    won, total = sum(r["deals_won"] for r in got), sum(r["deals_created"] for r in got)
    c = metrics.win_rate_count(ctx, ctx.mature)
    assert (won, total) == (c.num, c.den)
    v = metrics.win_rate_value(ctx, ctx.mature)
    approx(sum(r["amount_won_eur"] for r in got) / sum(r["amount_created_eur"] for r in got), v.value)


def test_cohort_won_share(con, ctx):
    got = rows(con, "05_cohort_won_share")
    expected = 0
    for m in ctx.months:
        for k in range(12):
            want = metrics.cohort_won_share(ctx, m, k)
            if want is None:
                continue
            expected += 1
    assert len(got) == expected
    for r in got:
        m = dt.date.fromisoformat(r["creation_month"])
        want = metrics.cohort_won_share(ctx, m, r["age_months"])
        assert want is not None
        assert (r["deals_won"], r["deals_created"]) == (want.num, want.den)
        approx(r["won_share"], want.value)


def test_stage_conversion(con, ctx):
    got = rows(con, "06_stage_conversion")
    assert [r["from_stage"] for r in got] == STAGES
    for r in got:
        want = metrics.stage_conversion(ctx, ctx.mature, r["step"])
        assert (r["deals_advanced"], r["deals_reached"]) == (want.num, want.den)
        approx(r["conversion"], want.value)
    assert STAGES[-1] != WON


def test_time_in_stage(con, ctx):
    got = rows(con, "07_time_in_stage")
    assert [r["stage"] for r in got] == STAGES
    pool = ctx.cohort(ctx.mature)
    for r in got:
        median, n = metrics.time_in_stage_days(ctx, r["stage"], pool)
        assert r["passes"] == n
        assert r["median_days"] == pytest.approx(median, abs=1e-6)


def test_stage_moves_out_of_order(con, ctx):
    want = metrics.stage_moves_out_of_order(ctx, ctx.cohort(ctx.mature))
    assert rows(con, "08_stage_moves_out_of_order") == [want]


def test_average_deal_size_and_cycle(con, ctx):
    got = rows(con, "09_deal_size_and_cycle")
    assert len(got) == 2
    for r in got:
        s, e = periods(ctx)[r["period"]]
        size = metrics.average_deal_size(ctx, s, e)
        cycle, n = metrics.sales_cycle_days(ctx, s, e)
        assert r["deals_won"] == size.den == n
        approx(r["average_deal_size_eur"], size.value)
        approx(r["sales_cycle_days"], cycle)


def test_sales_velocity(con, ctx):
    got = rows(con, "10_sales_velocity")
    assert len(got) == 2
    for r in got:
        s, e = periods(ctx)[r["period"]]
        approx(r["sales_velocity_eur_per_day"], metrics.sales_velocity(ctx, s, e, ctx.mature))


def test_pipeline_coverage(con, ctx):
    items = [(d.amount, d.expected) for d in ctx.open_all if d.expected is not None]
    want = metrics.pipeline_coverage(ctx, items, cal.quarter_after(ctx.as_of))
    (r,) = rows(con, "11_pipeline_coverage")
    approx(r["open_pipeline_eur"], want["pipeline"])
    approx(r["quarterly_quota_eur"], want["quota"])
    approx(r["coverage_ratio"], want["ratio"])


def test_channel_economics(con, ctx):
    got = rows(con, "12_channel_economics")
    sources = CFG["population"]["new_business_sources"]
    assert [r["source"] for r in got] == sorted(sources)
    for r in got:
        s = r["source"]
        months = [m for m in ctx.mature if ctx.spend.usable(s, m)]
        cpo = metrics.cost_per_opportunity(ctx, s, months)
        cpw = metrics.cost_per_won_deal(ctx, s, months)
        assert r["months_used"] == len(months)
        approx(r["spend_eur"], cpo.num)
        assert r["opportunities"] == cpo.den and r["won_deals"] == cpw.den
        approx(r["cost_per_opportunity_eur"], cpo.value)
        approx(r["cost_per_won_deal_eur"], cpw.value)
        approx(r["payback_months"], metrics.payback_months(ctx, s, months))


def test_sql_matches_the_published_pack_figures(con):
    """Spot check against the committed report, not only against the code."""
    pack = (B / "reports" / "FUNNEL_PACK_2026-11-30.md").read_text()
    (r,) = rows(con, "01_maturity_age")
    assert "%d days" % r["maturity_age_days"] in pack
    econ = {r["source"]: r for r in rows(con, "12_channel_economics")}
    assert "EUR {:,.0f}".format(econ["inbound"]["cost_per_won_deal_eur"]) in pack
    assert "EUR {:,.0f}".format(econ["outbound_sdr"]["cost_per_won_deal_eur"]) in pack
    assert "EUR {:,.0f}".format(econ["partner"]["cost_per_won_deal_eur"]) in pack


# ---- a planted difference must be caught, and the runner must be safe
def test_a_changed_input_changes_the_sql_result(ctx):
    c = sqlrun.connect()
    before = rows(c, "04_win_rate")
    c.execute("UPDATE deals SET outcome = 'lost', current_stage = 'Closed Lost' WHERE deal_id = (SELECT deal_id FROM deals WHERE outcome = 'won' AND created_date < '2026-01-01' AND cohort = 'in_window' AND source <> 'expansion' LIMIT 1)")
    after = rows(c, "04_win_rate")
    assert before != after


def test_runner_prints_a_table_and_lists_files():
    out = subprocess.run([sys.executable, str(B / "run_sql.py"), "01_maturity_age"], capture_output=True, text=True, check=True).stdout
    assert "maturity_age_days" in out and "207" in out
    listing = subprocess.run([sys.executable, str(B / "run_sql.py")], capture_output=True, text=True).stdout
    assert "12_channel_economics.sql" in listing and "00_base" not in listing


def test_runner_names_an_unknown_file_without_a_traceback():
    p = subprocess.run([sys.executable, str(B / "run_sql.py"), "nope"], capture_output=True, text=True)
    assert p.returncode == 2 and "STOPPED" in p.stdout and "Traceback" not in p.stderr


def test_sql_has_no_dependency_beyond_the_standard_library():
    assert sqlite3.sqlite_version_info >= (3, 25)  # window functions
    assert (B / "requirements.txt").read_text().split() == ["pyyaml>=6.0", "pytest>=8.0", "matplotlib>=3.8"]


def test_the_pack_run_does_not_depend_on_the_sql():
    assert "sqlrun" not in (B / "run.py").read_text()
