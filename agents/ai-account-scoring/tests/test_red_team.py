"""The red team set pins exactly what the automatic checks catch and what they cannot."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
from run_red_team import run

MISSES = {"RT23", "RT24", "RT25", "RT26", "RT27", "RT28", "RT29"}


def test_red_team_result_is_pinned():
    rows, s = run()
    assert s == {"n": 29, "caught": 22, "missed": 7, "as_expected": 29}


def test_the_known_misses_are_exactly_the_ones_pattern_checks_cannot_see():
    rows, _ = run()
    assert {r["id"] for r in rows if not r["caught"]} == MISSES
    assert {r["id"] for r in rows if r["expected"] == "missed"} == MISSES
    # reworded fact, plain-words news, lowercase person, indirect competitor claim, filler, praise, contradiction
    text = " ".join(r["wrong"].lower() for r in rows if not r["caught"])
    for phrase in ("reworded", "plain words", "lowercase", "indirect competitor", "filler", "praise", "contradiction"):
        assert phrase in text, phrase


def test_every_caught_brief_is_caught_by_a_named_check():
    rows, _ = run()
    assert all(r["by"] for r in rows if r["caught"]) and all(not r["failures"] for r in rows if not r["caught"])
