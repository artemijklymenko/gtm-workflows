"""Offline tests for hubspot/step_compare.py, with a fake client. No network."""

import json
from decimal import Decimal

import pytest

import step_compare
import step_seed
from client import HubSpotError
from fake_hubspot import FakeHubSpot


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    """A fake HubSpot with every case seeded, and the step modules pointed at a temporary state folder."""
    for module in (step_seed, step_compare):
        monkeypatch.setattr(module, "STATE", tmp_path / "state")
        monkeypatch.setattr(module, "RESULTS", tmp_path / "results")
    fake = FakeHubSpot()
    step_seed.run(fake)
    fake.calls.clear()
    return fake, tmp_path


def report(tmp_path):
    return (tmp_path / "results" / "COMPARE.md").read_text(encoding="utf-8")


def record_id(tmp_path, case_id, line=None):
    entry = json.loads((tmp_path / "state" / "seed.json").read_text())["cases"][case_id]
    return entry["quote_id"] if line is None else entry["lines"][line]


def run(fake, waits=None):
    return step_compare.run(fake, sleep=(waits.append if waits is not None else (lambda seconds: None)))


# --- The match rule -------------------------------------------------------------------------------

TOL = Decimal("0.005")


@pytest.mark.parametrize("name,actual,expected,verdict", [
    ("nb_annual_list", "40000.00", Decimal("40000"), "match"),
    ("nb_annual_list", "0.00", Decimal(0), "match"),                       # strings with two decimals
    ("nb_effective_discount_pct", "0", Decimal("0.00"), "match"),
    ("nb_effective_discount_pct", "10.010000000000002", Decimal("10.01"), "match"),   # float noise
    ("nb_annual_net", "35995.99999999999", Decimal("35996.00"), "match"),
    ("nb_annual_net", "35996.004", Decimal("35996.00"), "match"),           # under half a step
    ("nb_annual_net", "35996.005", Decimal("35996.00"), "mismatch"),        # half a step is not under half a step
    ("nb_effective_discount_pct", "10.00", Decimal("10.01"), "mismatch"),   # one full step: an exact-half rounding difference
    ("nb_line_annual_list", "40000.01", Decimal("40000"), "mismatch"),
    ("nb_line_bad", "0.0", Decimal(0), "match"),                            # exact numbers: "0.0" is 0
    ("nb_line_bad", "1", Decimal(0), "mismatch"),
    ("nb_line_discount_used", "10.001", Decimal("10"), "mismatch"),         # not a tolerant property
    ("nb_line_bad", "0.004", Decimal(0), "mismatch"),
    ("nb_route_outcome", "auto_approved", "auto_approved", "match"),
    ("nb_route_outcome", "auto_approved ", "auto_approved", "mismatch"),
    ("nb_required_approver", "Finance", "finance", "mismatch"),
    ("nb_required_approver", "none", "none", "match"),
    ("nb_annual_list", "abc", Decimal("1"), "mismatch"),
    ("nb_annual_list", None, Decimal("1"), "blank"),
    ("nb_annual_list", "", Decimal("1"), "blank"),
    ("nb_route_outcome", None, "deal_desk", "blank"),
    ("nb_route_outcome", None, None, "match"),                              # blank expected, blank found
    ("nb_route_outcome", "deal_desk", None, "mismatch"),
])
def test_judge(name, actual, expected, verdict):
    assert step_compare.judge(name, actual, expected, TOL) == verdict


def test_the_tolerance_comes_from_the_policy_rounding_step():
    assert step_compare.half_step({"rounding_decimals": 2}) == Decimal("0.005")
    assert step_compare.half_step({"rounding_decimals": 1}) == Decimal("0.05")
    assert step_compare.half_step({"rounding_decimals": 0}) == Decimal("0.5")


def test_a_value_must_agree_with_the_engine_and_the_simulator():
    both = {"engine": Decimal("10.01"), "simulator": Decimal("10.01")}
    assert step_compare.judge_all("nb_effective_discount_pct", "10.01", both, TOL) == "match"
    split = {"engine": Decimal("10.01"), "simulator": Decimal("10.00")}
    assert step_compare.judge_all("nb_effective_discount_pct", "10.01", split, TOL) == "mismatch"
    assert step_compare.judge_all("nb_effective_discount_pct", None, split, TOL) == "blank"


# --- Full comparison ---------------------------------------------------------------------------------

def test_a_correct_hubspot_matches_on_every_quote(seeded):
    fake, tmp_path = seeded
    waits = []
    run(fake, waits)
    text = report(tmp_path)
    assert text.splitlines()[0].startswith("Mode: FULL")
    assert "Result: PASS" in text
    assert "- Matched: 44" in text and "- Mismatched: 0" in text and "- Not calculated (still blank at the last read): 0" in text
    assert len([line for line in text.splitlines() if line.startswith("| ") and line.split("|")[8].strip() == "match"]) == 44
    assert waits == []                                                     # nothing was blank, so no waiting
    assert "- Reads used: 1 of at most 6" in text


def test_compare_sends_only_get_requests(seeded):
    fake, _ = seeded
    run(fake)
    assert {method for method, _ in fake.calls} == {"GET"}
    assert fake.writes() == []


def test_values_with_two_decimals_as_text_match(seeded):
    fake, tmp_path = seeded
    quote_id = record_id(tmp_path, "net-30")
    fake.reads[quote_id] = 5
    assert fake.values("quotes", quote_id)["nb_effective_discount_pct"] == "0.00"      # the fake returns "0.00" like HubSpot
    run(fake)
    assert "Result: PASS" in report(tmp_path)


def test_a_wrong_text_value_is_a_mismatch_with_both_expected_values(seeded):
    fake, tmp_path = seeded
    qid = record_id(tmp_path, "tier-B-first-at")
    fake.override[(qid, "nb_required_approver")] = "sales_manager"
    with pytest.raises(HubSpotError):
        run(fake)
    text = report(tmp_path)
    assert "Result: FAIL" in text and "- Mismatched: 1" in text and "- Matched: 43" in text
    assert "- tier-B-first-at, quote, nb_required_approver: expected engine none, simulator none; actual 'sales_manager'" in text


def test_one_cent_off_is_a_mismatch_and_float_noise_is_not(seeded):
    fake, tmp_path = seeded
    noisy, off = record_id(tmp_path, "tier-A-first-over"), record_id(tmp_path, "tier-B-last-at")
    fake.override[(noisy, "nb_effective_discount_pct")] = "10.010000000000002"
    fake.override[(off, "nb_annual_net")] = "30875.01"                       # 47500 less 35 percent is 30875.00
    with pytest.raises(HubSpotError):
        run(fake)
    text = report(tmp_path)
    assert "- Mismatched: 1" in text
    assert "tier-B-last-at, quote, nb_annual_net" in text and "tier-A-first-over" not in text.split("## Mismatches")[1]


def test_a_wrong_line_value_is_reported_on_the_line(seeded):
    fake, tmp_path = seeded
    line = record_id(tmp_path, "ex02-sales-manager-discount", 0)
    fake.override[(line, "nb_line_billings_per_year")] = "4"
    with pytest.raises(HubSpotError):
        run(fake)
    text = report(tmp_path)
    assert "- ex02-sales-manager-discount, line L1 Platform, nb_line_billings_per_year: expected simulator 1; actual " in text
    assert "; actual '4'" in text and "- Mismatched: 1" in text


# --- Not calculated ------------------------------------------------------------------------------------

def test_blank_values_are_re_read_and_then_match(seeded):
    fake, tmp_path = seeded
    fake.blank_reads = 2
    waits = []
    run(fake, waits)
    text = report(tmp_path)
    assert "Result: PASS" in text and "- Matched: 44" in text
    assert len(waits) == 2 and set(waits) == {step_compare.WAIT_SECONDS}
    assert "- Reads used: 3 of at most 6" in text


def test_a_value_that_stays_blank_is_not_calculated_and_not_a_mismatch(seeded):
    fake, tmp_path = seeded
    qid, lid = record_id(tmp_path, "net-61"), record_id(tmp_path, "ex01-auto-approved-standard", 0)
    fake.always_blank |= {(qid, "nb_required_approver"), (qid, "nb_route_outcome"), (lid, "nb_line_annual_net")}
    waits = []
    with pytest.raises(HubSpotError):
        run(fake, waits)
    text = report(tmp_path)
    assert "Result: FAIL" in text
    assert "- Matched: 42" in text and "- Mismatched: 0" in text
    assert "- Not calculated (still blank at the last read): 2" in text
    assert "- net-61, quote, nb_required_approver: expected engine deal_desk, simulator deal_desk; actual blank" in text
    assert "- ex01-auto-approved-standard, line L1 Seats, nb_line_annual_net: expected simulator" in text
    assert len(waits) == step_compare.READS - 1                            # bounded: it stopped waiting
    assert "- Reads used: 6 of at most 6" in text
    assert "| net-61 | payment_edge | deal_desk |" in text and "not calculated" in text


def test_a_stale_wrong_value_that_later_settles_is_a_match(seeded):
    fake, tmp_path = seeded
    qid = record_id(tmp_path, "term-12m")
    wrong = {"nb_annual_list": "0.00"}
    original = fake.values

    def values(obj, record_id_):
        out = original(obj, record_id_)
        if record_id_ == qid and fake.reads[record_id_] < 3:
            out.update(wrong)                                              # a rollup that is not filled in yet
        return out
    fake.values = values
    waits = []
    run(fake, waits)
    assert "Result: PASS" in report(tmp_path) and len(waits) == 2


# --- Line-only mode -----------------------------------------------------------------------------------------

def test_line_only_mode_when_the_quote_calculations_are_missing(seeded):
    fake, tmp_path = seeded
    fake.properties["quotes"] = fake.properties["quotes"] - set(step_compare.QUOTE_VALUES)
    fake.calls.clear()
    run(fake)
    text = report(tmp_path)
    first = text.splitlines()[0]
    assert first.startswith("Mode: LINE-ONLY") and "nb_required_approver" in first
    assert "Result: PASS (line values only; the quote calculations were not compared)" in text
    assert "| ex01-auto-approved-standard | example | - | - | - | - |" in text
    quote_reads = [p for m, p in fake.calls if "/crm/v3/objects/quotes/" in p]
    assert quote_reads                                                      # the quote is still read, for its inputs
    checked = [line for line in text.splitlines() if line.startswith("| ex01-")][0].split("|")[7].strip()
    assert checked == "39 of 39"                                           # three lines, 13 values on each


def test_line_only_mode_does_not_judge_quote_values(seeded):
    fake, tmp_path = seeded
    fake.properties["quotes"] = fake.properties["quotes"] - {"nb_route_outcome"}
    qid = record_id(tmp_path, "net-61")
    fake.override[(qid, "nb_required_approver")] = "finance"                  # wrong, but not looked at in this mode
    run(fake)
    assert "Mode: LINE-ONLY" in report(tmp_path).splitlines()[0] and "- Matched: 44" in report(tmp_path)


def test_a_missing_line_calculation_is_a_failure_in_either_mode(seeded):
    fake, tmp_path = seeded
    fake.properties["line_items"] = fake.properties["line_items"] - {"nb_line_bad"}
    with pytest.raises(HubSpotError):
        run(fake)
    assert "line item calculation nb_line_bad does not exist" in report(tmp_path)


# --- Structure -----------------------------------------------------------------------------------------------------

def test_a_case_that_was_never_seeded_is_reported_and_fails(seeded):
    fake, tmp_path = seeded
    path = tmp_path / "state" / "seed.json"
    state = json.loads(path.read_text())
    del state["cases"]["net-31"]
    path.write_text(json.dumps(state))
    with pytest.raises(HubSpotError):
        run(fake)
    text = report(tmp_path)
    assert "- Not seeded or not read: 1" in text and "case net-31 is not in state/seed.json" in text


def test_lines_that_are_not_associated_fail_the_quote(seeded):
    fake, tmp_path = seeded
    qid = record_id(tmp_path, "ex02-sales-manager-discount")
    fake.links[qid].pop()
    with pytest.raises(HubSpotError):
        run(fake)
    assert "lines not associated with the quote" in report(tmp_path)


def test_an_input_that_hubspot_changed_fails_the_quote(seeded):
    fake, tmp_path = seeded
    lid = record_id(tmp_path, "tier-A-last-at", 0)
    fake.records["line_items"][lid]["hs_discount_percentage"] = "29.5"
    with pytest.raises(HubSpotError):
        run(fake)
    assert "input hs_discount_percentage: wrote '30', HubSpot returns '29.5'" in report(tmp_path)


def test_an_unreadable_quote_is_a_failure_and_the_rest_are_still_compared(seeded):
    fake, tmp_path = seeded
    qid = record_id(tmp_path, "net-60")
    fake.fail_on = [("GET", f"/crm/v3/objects/quotes/{qid}")]
    with pytest.raises(HubSpotError):
        run(fake)
    text = report(tmp_path)
    assert "- Matched: 43" in text and "could not read" in text


def test_the_counts_add_up(seeded):
    fake, tmp_path = seeded
    fake.always_blank.add((record_id(tmp_path, "net-30"), "nb_annual_net"))
    fake.override[(record_id(tmp_path, "net-31"), "nb_route_outcome")] = "deal_desk"
    fake.records["quotes"][record_id(tmp_path, "net-60")]["nb_payment_terms_days"] = "61"
    with pytest.raises(HubSpotError):
        run(fake)
    text = report(tmp_path)
    numbers = {}
    for key in ("Matched", "Mismatched", "Not calculated (still blank at the last read)",
                "Failed another check (association, input changed by HubSpot, unreadable)", "Not seeded or not read"):
        numbers[key] = int(text.split(f"- {key}: ")[1].split("\n")[0])
    assert sum(numbers.values()) == 44
    assert list(numbers.values()) == [41, 1, 1, 1, 0]


def test_the_rounding_probe_values_are_written_as_text(seeded):
    fake, tmp_path = seeded
    run(fake)
    text = report(tmp_path)
    assert "## Rounding probe" in text
    assert "rounding-probe-exact-half: nb_annual_list" in text and "nb_effective_discount_pct 10.01" in text
