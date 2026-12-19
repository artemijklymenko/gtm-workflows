"""The seed check: other draws of the generator, same rules."""
import csv

from cashcast import seedcheck, util
from test_run import BUILD, built  # noqa: F401  (the module-scoped fixture builds into a folder)

CFG = util.load_config()


def fake(seed, a, b, c, win4, early=1, role="other draw"):
    res = {"deteriorating": 6, "deteriorating_flagged": 4, "events_flagged_early": early, "events": 15, "false_alarms": 2, "flagged": 8}
    return {"seed": seed, "a": a, "b": b, "c": c, "win": {1: "B", 4: win4, 8: "A", 13: "A"}, "margin": 1.5, "res": res, "role": role}


def test_summary_counts_winners_and_ranges():
    rs = [fake(1, 0.3, 0.2, 0.21, "B", early=2, role="build seed"), fake(2, 0.2, 0.3, 0.3, "A", early=5), fake(3, 0.4, 0.3, 0.3, "B", early=3)]
    s = seedcheck.summary(rs)
    assert s["four_week_winner_counts"] == {"A": 1, "B": 2, "C": 0} and s["a_beats_b_at_4"] == 1
    assert (s["min_early"], s["max_early"], s["draws"], s["others"]) == (2, 5, 3, 2)


def test_markdown_states_the_winner_counts_from_the_rows():
    rs = [fake(1, 0.3, 0.2, 0.21, "B", role="build seed"), fake(2, 0.2, 0.3, 0.3, "A")]
    md = seedcheck.markdown(rs, [1, 4, 8, 13])
    assert "A in 1 of 2 draws, B in 1 and C in 0" in md and "B, B, A, A" in md


def test_the_check_runs_other_seeds_and_the_build_seed_row_matches_the_backtest(built):  # noqa: F811
    b, summary = built
    rows = list(csv.DictReader(open(b / "out/seed_check.csv")))
    assert len(rows) == 1 + len(CFG["seed_check"]["seeds"])
    assert rows[0]["seed"] == str(CFG["seed"]) and rows[0]["role"] == "build seed"
    assert rows[0]["winner_4wk"] == summary["winner"]["4"]
    assert abs(float(rows[0]["a_4wk_error"]) - summary["wape"]["A_4"]) < 5e-5
    assert len({r["seed"] for r in rows}) == len(rows)


def test_committed_seed_check_matches_a_fresh_run(built):  # noqa: F811
    b, _ = built
    for o in ("out/seed_check.csv", "reports/SEED_CHECK.md"):
        assert (BUILD / o).read_bytes() == (b / o).read_bytes(), o


def test_readme_seed_check_sentences_match_the_committed_file():
    rows = list(csv.DictReader(open(BUILD / "out/seed_check.csv")))
    words = {0: "never", 1: "once", 2: "twice", 3: "three times", 4: "four times", 5: "five times"}
    n = {m: sum(r["winner_4wk"] == m for r in rows) for m in "ABC"}
    text = (BUILD / "notes" / "DETAIL.md").read_text()
    assert f"the 4-week winner was A {words[n['A']]}, B {words[n['B']]} and C {words[n['C']]}" in text
    early = [int(r["events_flagged_early"]) for r in rows]
    assert f"ranged from {min(early)} to {max(early)} of {rows[0]['events']}" in text
    assert len(rows) == 5 and n["A"] + n["B"] == 4 and "B or A lead in four of five draws" in text


def test_early_warning_report_says_the_check_is_partly_circular():
    text = (BUILD / "reports/EARLY_WARNING.md").read_text()
    assert "partly circular" in text and "70%" in text and "6%" in text
