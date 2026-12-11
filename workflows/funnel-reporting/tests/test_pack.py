import csv
import datetime as dt
import json
import math
import shutil
from pathlib import Path

import pytest

import run as run_module
from funnelpack import checks, config, dataset, dictionary, facts, freshness, load, writer
from funnelpack.facts import ConsistencyError, Facts
from funnelpack.pack import Pack

ROOT = config.find_root()
CFG = config.load_config()
PACK = "FUNNEL_PACK_2026-11-30.md"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("build")
    summary = run_module.main(build_dir=out, quiet=True)
    return out, summary


@pytest.fixture(scope="module")
def ds_pack():
    ds = dataset.build(ROOT, config.BUILD_DIR, CFG)
    pack = Pack(ds)
    md = pack.build()
    return ds, pack, md


def read_csv(name):
    with open(ROOT / "data" / "out" / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---- files and facts
def test_run_writes_the_expected_files(built):
    out, _ = built
    for name in ("reports/" + PACK, "reports/METRIC_DICTIONARY.md", "reports/charts/stage_funnel.png", "reports/charts/cohort_heat.png",
                 "reports/charts/naive_vs_matured.png", "out/pack_facts.json", "out/quarantine.csv", "VALIDATION.md",
                 "inputs/channel_spend_monthly.csv", "answer/planted_spend_problems.csv"):
        assert (out / name).is_file(), name


def test_pack_has_the_sections_in_order(built):
    md = (built[0] / "reports" / PACK).read_text()
    heads = [l for l in md.splitlines() if l.startswith("## ")]
    assert [h[:5] for h in heads[:6]] == ["## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6."]
    assert md.startswith("# Weekly funnel pack, Monday 2026-11-30")


def test_every_registered_figure_appears_in_the_pack(built):
    out, _ = built
    md = (out / "reports" / PACK).read_text()
    for e in json.loads((out / "out" / "pack_facts.json").read_text()):
        assert e["text"] in md, e["id"]


def test_repeated_figures_are_registered_in_several_sections(ds_pack):
    _, pack, _ = ds_pack
    by_id = {e["id"]: e for e in pack.f.listing()}
    for fid in ("mature_deals", "mature_won", "win_rate_pooled", "maturity_days", "h_opps_cur", "h_opps_prior"):
        assert len(by_id[fid]["sections"]) >= 2, fid


def test_one_figure_one_text_across_the_pack(ds_pack):
    _, pack, md = ds_pack
    # the pooled win rate string appears in every place it is used and nowhere as a different number
    text = pack.f.text["win_rate_pooled"]
    assert md.count(text) >= 4
    assert "11.2%" == text


def test_facts_reject_two_values_for_one_id():
    f = Facts()
    f.show("x", 1, str, "a")
    with pytest.raises(ConsistencyError, match="two values"):
        f.show("x", 2, str, "b")


def test_facts_same_value_twice_is_fine():
    f = Facts()
    assert f.show("x", 1, str, "a") == f.show("x", 1, str, "b")
    assert f.listing()[0]["sections"] == ["a", "b"]


def test_formatters():
    assert facts.pct1(0.1234) == "12.3%" and facts.pct1(None) == "n/a"
    assert facts.eur(1234567.4) == "EUR 1,234,567" and facts.num(12345) == "12,345"
    assert facts.ratio(3.98) == "4.0x" and facts.days(107.6) == "108 days"


# ---- consistency checks
def test_checks_pass_on_the_real_pack(ds_pack):
    _, pack, md = ds_pack
    assert checks.run_checks(pack) == []
    assert checks.check_text(pack, md) == []


def test_check_fails_when_a_segment_count_is_wrong(ds_pack):
    _, pack, _ = ds_pack
    pack.t["by_segment"][0]["deals"] += 1
    try:
        fails = checks.run_checks(pack)
    finally:
        pack.t["by_segment"][0]["deals"] -= 1
    assert any("by segment do not sum" in f for f in fails)


def test_check_fails_when_a_funnel_count_is_wrong(ds_pack):
    _, pack, _ = ds_pack
    pack.t["funnel"][1]["reached"] += 1
    try:
        fails = checks.run_checks(pack)
    finally:
        pack.t["funnel"][1]["reached"] -= 1
    assert any("stage history" in f or "identity" in f for f in fails)


def test_check_fails_when_source_counts_do_not_add_up(ds_pack):
    _, pack, _ = ds_pack
    row = [r for r in pack.t["headline"] if r["key"] == "mix_inbound"][0]
    row["current"].num += 1
    try:
        fails = checks.run_checks(pack)
    finally:
        row["current"].num -= 1
    assert any("by source do not sum" in f for f in fails)


def test_check_text_catches_a_figure_missing_from_the_page(ds_pack):
    _, pack, md = ds_pack
    assert checks.check_text(pack, md.replace("11.2%", "X")) != []


def test_pack_is_not_written_when_a_check_fails(tmp_path, monkeypatch, ds_pack):
    ds, _, _ = ds_pack
    monkeypatch.setattr(checks, "run_checks", lambda pack: ["Totals by segment differ."])
    with pytest.raises(ConsistencyError, match="Totals by segment differ"):
        writer.write_all(ds, tmp_path)
    assert not list(tmp_path.rglob("FUNNEL_PACK*"))


def test_totals_by_segment_source_rep_equal_overall(ds_pack):
    _, pack, _ = ds_pack
    wr = pack.t["win_rate_pooled"]
    for dim in ("segment", "source", "rep"):
        assert sum(e["deals"] for e in pack.t["by_" + dim]) == wr.den == 348
        assert sum(e["win_rate"].num for e in pack.t["by_" + dim]) == wr.num == 39


# ---- a second implementation, straight from the CSV rows
def independent_maturity(deals_rows):
    nb = [r for r in deals_rows if r["cohort"] == "in_window" and r["source"] != "expansion"]
    cycles = sorted((dt.date.fromisoformat(r["close_date"]) - dt.date.fromisoformat(r["created_date"])).days
                    for r in nb if r["outcome"] != "open")
    k = math.ceil(0.9 * len(cycles))
    return nb, cycles[k - 1]


def test_maturity_age_matches_an_independent_calculation(ds_pack):
    ds, _, _ = ds_pack
    nb, age = independent_maturity(read_csv("deals.csv"))
    assert ds.ctx.maturity_days == age == 207


def test_matured_win_rate_matches_an_independent_calculation(ds_pack):
    _, pack, _ = ds_pack
    nb, age = independent_maturity(read_csv("deals.csv"))
    as_of = dt.date(2026, 11, 30)
    first_of = lambda s: s[:7]  # noqa: E731
    mature = set()
    for m in range(12):
        y, mo = divmod(2025 * 12 + 11 + m, 12)
        start = dt.date(y, mo + 1, 1)
        end = (dt.date(y + (mo + 1) // 12, (mo + 1) % 12 + 1, 1) - dt.timedelta(days=1))
        if end + dt.timedelta(days=age) <= as_of:
            mature.add(start.strftime("%Y-%m"))
    pool = [r for r in nb if first_of(r["created_date"]) in mature]
    won = sum(1 for r in pool if r["outcome"] == "won")
    assert (won, len(pool)) == (39, 348)
    wr = pack.t["win_rate_pooled"]
    assert (wr.num, wr.den) == (won, len(pool))
    amount_won = sum(float(r["amount_eur"]) for r in pool if r["outcome"] == "won")
    amount_all = sum(float(r["amount_eur"]) for r in pool)
    assert pack.f.raw["win_rate_value_pooled"] == pytest.approx(amount_won / amount_all)


def test_stage_reach_matches_raw_history_rows(ds_pack):
    _, pack, _ = ds_pack
    deals = {r["deal_id"]: r for r in read_csv("deals.csv")}
    nb_ids = {k for k, r in deals.items() if r["cohort"] == "in_window" and r["source"] != "expansion" and r["created_date"] < "2026-05-01"}
    order = ["Discovery", "Qualified", "Solution Fit", "Proposal", "Negotiation", "Closed Won"]
    best = {}
    for h in read_csv("deal_stage_history.csv"):
        if h["deal_id"] in nb_ids and h["to_stage"] in order:
            best[h["deal_id"]] = max(best.get(h["deal_id"], -1), order.index(h["to_stage"]))
    reached = [sum(1 for v in best.values() if v >= i) for i in range(6)]
    assert reached == [r["reached"] for r in pack.t["funnel"]] + [pack.t["funnel"][-1]["advanced"]]


def test_naive_rate_is_lower_than_matured_and_both_are_shown(ds_pack):
    _, pack, md = ds_pack
    ex = pack.t["example"]
    assert ex["naive"].value < ex["matured"].value / 3
    assert pack.f.text["young_naive"] in md and pack.f.text["win_rate_pooled"] in md


def test_headline_rows_cover_every_named_metric(ds_pack):
    _, pack, md = ds_pack
    for label in ("Opportunities created", "Pipeline created", "Win rate (by count)", "Win rate (by value)", "Average deal size",
                  "Sales cycle length", "Sales velocity", "Pipeline coverage", "Source mix"):
        assert label in md
    assert "Win rate |" not in md   # never an unqualified win rate


def test_guard_stopped_a_false_alarm_on_the_real_data(ds_pack):
    _, pack, md = ds_pack
    assert pack.t["stopped"] and "Where the guard stopped a false alarm" in md
    assert all(not r["verdict"].called for r in pack.t["stopped"])


def test_cohort_table_marks_immature_cells(ds_pack):
    _, pack, md = ds_pack
    assert "*0.0%*" in md and "(not mature)" in md
    row = pack.t["cohort"][0]
    assert row["cells"][3]["settled"] is False and row["cells"][8]["settled"] is True


def test_dictionary_file_renders_every_metric(built):
    out, _ = built
    text = (out / "reports" / "METRIC_DICTIONARY.md").read_text()
    for e in dictionary.load_dictionary():
        assert "(`%s`)" % e["name"] in text and e["definition"] in text


def test_dictionary_check_finds_problems():
    entries = dictionary.load_dictionary()
    assert dictionary.check(entries) == []
    assert any("appears twice" in p for p in dictionary.check(entries + [dict(entries[0])]))
    broken = [dict(entries[0], function="nope")] + entries[1:]
    assert any("no function" in p for p in dictionary.check(broken))
    assert any("no entry" in p for p in dictionary.check(entries[1:]))
    assert any("empty" in p for p in dictionary.check([dict(entries[0], owner="")] + entries[1:]))


def test_names_of_win_rate_metrics_are_distinct():
    names = [e["name"] for e in dictionary.load_dictionary()]
    assert "win_rate_count" in names and "win_rate_value" in names and "win_rate" not in names
    assert len(names) == len(set(names))


# ---- reproducibility and isolation
def test_two_runs_are_byte_identical(built, tmp_path):
    out, _ = built
    run_module.main(build_dir=tmp_path, quiet=True)
    for name in ("reports/" + PACK, "reports/METRIC_DICTIONARY.md", "out/pack_facts.json", "out/quarantine.csv", "VALIDATION.md",
                 "inputs/channel_spend_monthly.csv", "answer/planted_spend_problems.csv"):
        assert (out / name).read_bytes() == (tmp_path / name).read_bytes(), name


def test_committed_files_equal_a_fresh_run(built):
    out, _ = built
    for name in ("reports/" + PACK, "reports/METRIC_DICTIONARY.md", "out/pack_facts.json", "out/quarantine.csv", "VALIDATION.md",
                 "inputs/channel_spend_monthly.csv", "answer/planted_spend_problems.csv"):
        assert (out / name).read_bytes() == (config.BUILD_DIR / name).read_bytes(), name


def test_pipeline_never_reads_the_answer_folder():
    allowed = {"validation.py", "gen_spend.py"}
    for p in (config.BUILD_DIR / "funnelpack").glob("*.py"):
        if p.name not in allowed:
            assert "answer" not in p.read_text(), p.name
    gen = (config.BUILD_DIR / "funnelpack" / "gen_spend.py").read_text()
    import re
    opens = re.findall(r"open\(answer[^)]*\)", gen)
    assert opens and all('"w"' in o for o in opens)   # written, never read


def test_pack_is_identical_with_the_answer_folder_gone(built, tmp_path):
    out, _ = built
    shutil.copytree(out / "inputs", tmp_path / "inputs")   # no answer/ folder here
    ds = dataset.build(ROOT, tmp_path, CFG)
    writer.write_all(ds, tmp_path)
    assert (tmp_path / "reports" / PACK).read_bytes() == (out / "reports" / PACK).read_bytes()
    assert not (tmp_path / "answer").exists()


def test_no_wall_clock_in_the_code():
    for p in (config.BUILD_DIR / "funnelpack").glob("*.py"):
        text = p.read_text()
        for bad in ("datetime.now", "date.today", "time.time(", "utcnow"):
            assert bad not in text, (p.name, bad)


def test_summary_matches_the_pack(built):
    out, summary = built
    md = (out / "reports" / PACK).read_text()
    assert summary["maturity_days"] == 207 and "207 days" in md
    assert "%.1f%%" % summary["win_rate_matured_pct"] in md
    assert "%.1f%%" % summary["win_rate_naive_young_pct"] in md


# ---- breaking the inputs on purpose
@pytest.fixture()
def fake_root(tmp_path):
    root = tmp_path / "repo"
    (root / "data" / "out").mkdir(parents=True)
    for n in ("accounts", "deals", "deal_stage_history", "deal_snapshots_weekly", "reps", "segments"):
        shutil.copy(ROOT / "data" / "out" / (n + ".csv"), root / "data" / "out" / (n + ".csv"))
    return root


def rewrite(path, fn):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    rows = fn(rows)
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)


def test_missing_shared_file_stops_with_a_message(fake_root, tmp_path):
    (fake_root / "data" / "out" / "deals.csv").unlink()
    with pytest.raises(load.InputError, match="not found: deals.csv"):
        run_module.main(build_dir=tmp_path / "b", quiet=True, root=fake_root)
    assert not list((tmp_path / "b").rglob("FUNNEL_PACK*"))


def test_empty_shared_file_stops_with_a_message(fake_root, tmp_path):
    (fake_root / "data" / "out" / "deal_stage_history.csv").write_text("")
    with pytest.raises(load.InputError, match="empty"):
        run_module.main(build_dir=tmp_path / "b", quiet=True, root=fake_root)


def test_stale_snapshots_stop_the_build(fake_root, tmp_path):
    rewrite(fake_root / "data" / "out" / "deal_snapshots_weekly.csv",
            lambda rows: [rows[0]] + [r for r in rows[1:] if r[0] <= "2026-11-02"])
    with pytest.raises(freshness.StaleData, match="was not built.*28 days before"):
        run_module.main(build_dir=tmp_path / "b", quiet=True, root=fake_root)
    assert not list((tmp_path / "b").rglob("FUNNEL_PACK*"))


def test_missing_week_stops_the_build(fake_root, tmp_path):
    rewrite(fake_root / "data" / "out" / "deal_snapshots_weekly.csv", lambda rows: [r for r in rows if r[0] != "2026-06-15"])
    with pytest.raises(freshness.StaleData, match="missing: 2026-06-15"):
        run_module.main(build_dir=tmp_path / "b", quiet=True, root=fake_root)


def test_cli_turns_failures_into_one_line_and_exit_code_2(fake_root, tmp_path, capsys):
    (fake_root / "data" / "out" / "deals.csv").unlink()
    assert run_module.cli(build_dir=tmp_path / "b", root=fake_root) == 2
    out = capsys.readouterr().out
    assert out.startswith("STOPPED: Input file not found: deals.csv") and "Traceback" not in out


def test_malformed_and_duplicate_deal_rows_are_quarantined_not_fatal(fake_root, tmp_path):
    def mutate(rows):
        header = rows[0]
        i_amount, i_date = header.index("amount_eur"), header.index("created_date")
        rows[5][i_amount] = "banana"
        rows[9][i_date] = "31/02/2026"
        rows.append(list(rows[20]))      # duplicate deal id
        return rows
    rewrite(fake_root / "data" / "out" / "deals.csv", mutate)
    out = tmp_path / "b"
    summary = run_module.main(build_dir=out, quiet=True, root=fake_root)
    q = (out / "out" / "quarantine.csv").read_text()
    assert "amount_eur is not a number" in q and "created_date is not a date" in q and "more than once" in q
    assert summary["quarantined_rows"] >= 3 + 4
    assert (out / "reports" / PACK).is_file()


def test_out_of_range_amount_is_quarantined(fake_root, tmp_path):
    def mutate(rows):
        rows[7][rows[0].index("amount_eur")] = "-100"
        return rows
    rewrite(fake_root / "data" / "out" / "deals.csv", mutate)
    out = tmp_path / "b"
    run_module.main(build_dir=out, quiet=True, root=fake_root)
    assert "not above zero" in (out / "out" / "quarantine.csv").read_text()


def test_history_for_unknown_deal_is_quarantined(fake_root, tmp_path):
    def mutate(rows):
        rows.append(["D99999", "1", "", "Discovery", "2026-01-05T09:00:00", "1000"])
        return rows
    rewrite(fake_root / "data" / "out" / "deal_stage_history.csv", mutate)
    out = tmp_path / "b"
    run_module.main(build_dir=out, quiet=True, root=fake_root)
    assert "not in the deals file" in (out / "out" / "quarantine.csv").read_text()


def test_missing_spend_file_still_builds_the_pack(built, tmp_path):
    ds = dataset.build(ROOT, tmp_path, CFG, spend_path=tmp_path / "nothing.csv")
    assert ds.ctx.spend is None and "not found" in ds.spend_note
    writer.write_all(ds, tmp_path)
    md = (tmp_path / "reports" / PACK).read_text()
    assert "Spend data is unavailable" in md


def test_spend_gap_in_the_mature_window_is_listed(ds_pack):
    _, _, md = ds_pack
    assert "partner 2026-03 (no spend row)" in md and "outbound_sdr 2026-02 (repeated with different values)" in md


def test_generated_spend_is_deterministic_and_plausible(tmp_path):
    from funnelpack import gen_spend
    rows, plants = gen_spend.generate(ROOT, tmp_path, CFG)
    rows2, _ = gen_spend.generate(ROOT, tmp_path, CFG)
    assert rows == rows2 and len(plants) == 5
    clean = [r for r in rows if isinstance(r[2], int) and r[2] > 0]
    assert all(2000 <= r[2] <= 80000 for r in clean)
    assert (tmp_path / "answer" / "planted_spend_problems.csv").is_file()


# ---- review fixes
def test_headline_win_rate_rows_name_their_creation_months(ds_pack):
    _, pack, md = ds_pack
    rows = [l for l in md.splitlines() if l.startswith("| Win rate (by") and "no clear change" in l]
    assert len(rows) >= 2 and all("creation months" in l for l in rows)
    assert "count a deal that is still open as not won" in md


def test_velocity_sentence_does_not_call_untested_inputs_unchanged(ds_pack):
    _, pack, md = ds_pack
    assert "4 of its 4 inputs" not in md
    assert "untested, which is not the same as unchanged" in md
    assert "held at one pooled figure" in md


def test_guard_text_does_not_count_alarms_it_cannot_support(ds_pack):
    _, pack, md = ds_pack
    assert "would have raised" not in md
    assert "The rows are not independent" in md


def test_economics_say_channel_spend_only(ds_pack):
    _, pack, md = ds_pack
    assert "channel spend only" in md.lower()
    t = (config.BUILD_DIR / "reports" / "METRIC_DICTIONARY.md").read_text()
    assert "not fully loaded" in t


def test_guard_history_fires_on_earlier_volume_rows(ds_pack):
    from funnelpack import validation
    ds, _, _ = ds_pack
    hist = validation.guard_history(ds)
    assert len(hist) == 7
    assert sum(len(called) for _, _, _, called in hist) > 0
    assert all(set(called) <= set(big) for _, _, big, called in hist)


def test_guard_history_ignores_outcomes_that_were_unknown_then(ds_pack):
    """Flipping every outcome and close date must not move the replayed volume rows."""
    import copy
    import datetime as dt
    from funnelpack import validation
    ds, _, _ = ds_pack
    before = validation.guard_history(ds)
    alt = copy.copy(ds)
    ctx = copy.copy(ds.ctx)
    deals = copy.deepcopy(ds.ctx.all_deals)
    for d in deals:
        d.outcome = "won" if d.outcome != "won" else "lost"
        d.close = d.created + dt.timedelta(days=30)
    ctx = type(ds.ctx)(ds.ctx.cfg, deals, ds.ctx.reps, spend=ds.ctx.spend)
    ctx.pack_date = ds.ctx.pack_date
    alt.ctx = ctx
    assert validation.guard_history(alt) == before


def test_validation_does_not_claim_a_blind_planted_check(built):
    out, _ = built
    t = (out / "VALIDATION.md").read_text()
    assert "nothing in the build was changed because of it" not in t
    assert "not an untouched test" in t
