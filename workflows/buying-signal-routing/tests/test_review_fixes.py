"""Tests for the fixes made after the independent review (CHANGELOG 13 to 25)."""
import pytest

from routing import backtest, validation
from routing.generate import load_generator_config


@pytest.fixture(scope="session")
def review_R(cfg, full_run, generated):
    """What the report code gets: the run, its backtest and the answer file of the same generated data."""
    bt = backtest.run_backtest(full_run["result"], full_run["ctx"], cfg)
    return {"cfg": cfg, "ctx": full_run["ctx"], "raw": full_run["raw"], "result": full_run["result"], "backtest": bt,
            "T": validation.load_truth(generated["answer"])}


# ---- fix 1: the whole-rule lift restates the planted share

def test_tied_alerts_hit_by_construction_and_the_split_adds_up(cfg, review_R):
    gcfg = load_generator_config()
    assert gcfg["lead_days"]["max"] < cfg["backtest"]["outcome_window_days"]      # the reason they must hit
    ts = validation.tied_split(review_R, review_R["T"])
    for g, r in ts.items():
        assert r["tied_hits"] == r["tied"]
        assert r["tied"] + r["other"]["units"] == r["all"]["units"]
    assert ts["all"]["tied"] > 0
    assert ts["web_visit"]["tied"] == 0 and ts["company_news"]["tied"] == 0


def test_without_its_tied_alerts_no_type_is_above_chance(review_R):
    ts = validation.tied_split(review_R, review_R["T"])
    assert ts["all"]["other"]["p_value"] > 0.05
    for g, r in ts.items():
        assert not (r["other"]["p_value"] < 0.05 and r["other"]["lift"] > 1), g


# ---- fix 2: alerted against cleared but not alerted

def test_alerted_against_cleared_by_hand(cfg):
    from datetime import date
    nb = {"A1": [date(2026, 3, 20)], "A2": [date(2026, 3, 10)]}      # A1 hit from the 2nd, A2 hit; A3 never
    day = date(2026, 3, 2)
    eligible = [("A1", day, "new_hire"), ("A2", day, "web_visit"), ("A3", day, "web_visit")]
    alerted = [("A1", day, "new_hire")]
    v = backtest.alerted_vs_cleared(eligible, alerted, nb, cfg)
    assert (v["groups"]["alerted"]["units"], v["groups"]["alerted"]["hits"]) == (1, 1)
    assert (v["groups"]["cleared, not alerted"]["units"], v["groups"]["cleared, not alerted"]["hits"]) == (2, 1)
    assert round(v["difference"], 3) == 0.5


def test_the_two_groups_partition_the_cleared_account_days(review_R):
    v = review_R["backtest"]["alerted_vs_cleared"]
    cleared = {(a, d) for a, d, _ in review_R["backtest"]["eligible_units"]}
    assert v["groups"]["alerted"]["units"] + v["groups"]["cleared, not alerted"]["units"] == len(cleared)
    assert v["groups"]["alerted"]["units"] == review_R["backtest"]["alerts"]["all"]["units"]


# ---- fix 3: what happened to the planted signals

def test_every_tied_signal_is_counted_once_and_every_block_has_a_blocker(review_R):
    T = review_R["T"]
    fate, blockers = validation.planted_fate(review_R, T)
    tied = [t for t in T.values() if t["planted_kind"] == "tied" and not t["malformed_reason"]]
    assert sum(fate.values()) == len(tied)
    assert sum(blockers.values()) == fate["suppression: recently_alerted"]
    assert "no earlier alert found" not in blockers


# ---- fix 4: what sits behind the volume headline

@pytest.fixture(scope="session")
def volume_extras(cfg, full_run):
    from routing import volume
    return volume.stage_table(full_run["result"], full_run["ctx"], cfg), volume.extras(full_run["result"], full_run["ctx"], cfg)


def test_the_pre_cap_maximum_is_reported_next_to_the_capped_one(cfg, volume_extras):
    table, x = volume_extras
    rows = {r["stage"]: r for r in table["rows"]}
    assert x["pre_cap_max_receiver"] >= rows["instant"]["max"]
    assert rows["instant"]["max"] <= cfg["routing"]["daily_cap"]            # holds by construction
    assert x["pre_cap_rep_days_over_cap"] >= 0


def test_weekdays_and_weekends_add_up_to_the_stage_totals(volume_extras):
    table, x = volume_extras
    for w, r in zip(x["weekday_rows"], table["rows"]):
        assert w["weekday"] + w["weekend"] == r["total"]
    assert x["weekdays"] + x["weekend_days"] == x["days"] == 365
    assert x["weekday_rows"][0]["mean_weekday_equivalent"] > x["weekday_rows"][0]["mean_calendar"]


def test_the_stage_shares_of_the_reduction_add_up(volume_extras):
    _, x = volume_extras
    red = x["reduction"]
    assert sum(red["removed"].values()) == red["from_all"]
    assert red["from_matched"] == red["removed"]["dedupe"] + red["removed"]["suppression"] + red["removed"]["scoring"] + red["removed"]["routing"]


def test_the_busiest_rep_day_is_a_burst(volume_extras):
    table, x = volume_extras
    assert x["busiest"]["items"] == table["rows"][0]["max"]
    assert x["busiest"]["largest_group"] >= x["burst"]["min"]
    assert x["busiest"]["after_dedupe"] < x["busiest"]["items"]


def test_the_per_rep_table_covers_every_alert(full_run, volume_extras):
    _, x = volume_extras
    assert sum(r["alerts"] for r in x["per_rep"]) == len(full_run["result"]["alerts"])
    assert sum(r["owned_alerts"] for r in x["per_rep"]) == len(full_run["result"]["alerts"])


# ---- fix 5: matching by feed

def test_matching_by_feed_adds_up(review_R):
    dec = {d["row"]: d for d in review_R["result"]["decisions"]}
    feeds, afeed, queue = validation.match_by_feed(dec, review_R["T"], review_R["result"])
    assert sum(f["auto"] for f in feeds.values()) == sum(1 for d in dec.values() if d["match_status"] == "matched")
    assert sum(f["alerts"] for f in afeed.values()) == len(review_R["result"]["alerts"])
    assert sum(queue.values()) == len(review_R["result"]["queue"])
    assert all(f["right"] <= f["auto"] for f in feeds.values())
    assert feeds["site_analytics"]["right"] / feeds["site_analytics"]["auto"] < min(f["right"] / f["auto"] for k, f in feeds.items() if k != "site_analytics")


# ---- fix 7: the chance test, its floor and its unit

def test_the_floor_is_written_as_a_floor():
    from routing.reports import pfmt
    assert pfmt(1 / 2001, 2000) == "below 0.0005 (the floor of 2,000 shuffles)"
    assert pfmt(0.2584, 2000) == "0.2584"


def test_no_document_writes_the_floor_as_a_bare_number():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for path in [root / "README.md", root / "notes/VALIDATION.md"] + list((root / "reports").glob("*.md")):
        for m in re.finditer(r"0\.0005", path.read_text(encoding="utf-8")):
            before = path.read_text(encoding="utf-8")[max(0, m.start() - 6):m.start()]
            assert before.lower().endswith("below "), f"{path.name}: bare 0.0005"


def test_first_alert_per_account_keeps_one_unit_per_account():
    from datetime import date
    u = [("A1", date(2026, 3, 9), "web_visit"), ("A1", date(2026, 3, 2), "new_hire"), ("A2", date(2026, 3, 5), "web_visit")]
    assert backtest.first_alert_per_account(u) == [("A1", date(2026, 3, 2), "new_hire"), ("A2", date(2026, 3, 5), "web_visit")]


def test_the_account_level_test_has_one_unit_per_account_and_a_chance_maximum(review_R):
    bt = review_R["backtest"]
    assert bt["account_level"]["all"]["units"] == bt["alert_accounts"] < bt["alerts"]["all"]["units"]
    for g, c in bt["account_level"].items():
        assert c["null_max_hits"] >= c["null_mean_hits"] >= 0
        assert c["hits"] <= c["units"]


# ---- fix 8: the base rate by half of the year

def test_the_two_halves_partition_the_alerts_in_the_window(review_R):
    bt = review_R["backtest"]
    for g in bt["alerts"]:
        assert bt["halves"]["first half"][g]["units"] + bt["halves"]["second half"][g]["units"] == bt["alerts"][g]["units"]
        assert bt["halves"]["first half"][g]["hits"] + bt["halves"]["second half"][g]["hits"] == bt["alerts"][g]["hits"]
    halves = validation.tied_by_half(review_R, review_R["T"])
    assert halves["first half"][1] + halves["second half"][1] == bt["alerts"]["all"]["units"]


# ---- fix 9: simulated outcomes are marked

RESPONSE_COLUMNS = {"final_state", "state", "status", "dismiss_reason"}


def test_every_file_with_a_simulated_response_says_so(cfg, full_run, tmp_path):
    import csv

    from routing import crm
    crm.write_outputs(full_run["result"], full_run["ctx"], cfg, tmp_path)
    seen = []
    for path in sorted(tmp_path.glob("*.csv")):
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        cols = set(rows[0]) if rows else set()
        if not cols & RESPONSE_COLUMNS:
            continue
        seen.append(path.name)
        assert "simulated" in cols, path.name
        for r in rows:
            has_response = any(r.get(c) for c in cols & {"final_state", "state"})
            assert (r["simulated"] == "true") == has_response, (path.name, r)
    assert set(seen) == {"alerts.csv", "crm_tasks.csv", "crm_signal_log.csv"}


def test_the_committed_output_files_carry_the_marker():
    import csv
    from pathlib import Path
    out = Path(__file__).resolve().parent.parent / "out"
    for name in ("alerts.csv", "crm_tasks.csv", "crm_signal_log.csv"):
        with open(out / name, encoding="utf-8") as f:
            assert "simulated" in csv.DictReader(f).fieldnames


# ---- fix 10: smaller wording

def test_the_misses_are_said_to_be_by_construction_and_the_demonstration_is_called_circular():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert "by construction" in (root / "notes/VALIDATION.md").read_text(encoding="utf-8").split("## 3. Duplicates")[1].split("## 4.")[0]
    assert "circular" in (root / "reports" / "BACKTEST.md").read_text(encoding="utf-8")
    assert "circular" in (root / "README.md").read_text(encoding="utf-8")


def test_changelog_entry_11_has_a_dated_correction_and_keeps_its_original_line():
    from pathlib import Path
    log = (Path(__file__).resolve().parent.parent / "notes/CHANGELOG.md").read_text(encoding="utf-8")
    entry = log.split("## 11.")[1].split("## 12.")[0]
    assert "no changes made afterwards to any rule" in entry
    assert "Correction, 2026-12-01" in entry and "found by reading counts" in entry


# ---- fix 11: what a real programme has that this does not

def test_the_readme_lists_what_a_real_programme_has():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    sec = text.split("## What a real signal programme has that this does not")[1].split("\n## ")[0]
    for word in ("holdout", "circular", "buying group", "bots", "consent", "dispositions", "first touch", "vendor cost", "ownership history"):
        assert word.lower() in sec.lower().replace("time-to-first-touch", "first touch"), word
    assert sec.count("\n- **") == 7


# ---- README tells the review

def test_what_breaks_tells_the_review_and_does_not_soften_it():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    sec = text.split("## What breaks, and how it was found")[1].split("\n## ")[0]
    assert "vacuous effect test" in sec and "separate reviewer that had not seen the build being made" in sec
    for word in ("measured the generator", "did not discriminate", "displaced some useful signals", "volume headline", "website feed",
                 "blind spots", "floor of 2,000 shuffles", "base rate", "no marker"):
        assert word in sec, word
