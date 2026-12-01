"""Offline tests for hubspot/step_seed.py, with a fake client. No network."""

import json

import pytest

import step_seed
from client import Abort, HubSpotError
from fake_hubspot import FakeHubSpot
from render_formulas import load_policy
from seed_cases import build_cases


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(step_seed, "STATE", tmp_path / "state")
    monkeypatch.setattr(step_seed, "RESULTS", tmp_path / "results")
    return tmp_path


@pytest.fixture(scope="module")
def case_list():
    cases, skipped = build_cases(load_policy())
    assert len(skipped) == 4                    # the credit cases: HubSpot refuses a negative price
    return cases


def creates(fake):
    return [(m, p) for m, p in fake.calls if (m == "POST" and not p.endswith("/search")) or m == "PUT"]


def probe_records(fake):
    """Records that exist before the seed step runs, like the six probe quotes. One has a name that is not NB-TEST at all."""
    ids = {"probe_quote": fake.add_record("quotes", {"hs_title": "NB-TEST probe blank"}),
           "other_quote": fake.add_record("quotes", {"hs_title": "Customer renewal 2027"}),
           "probe_line": fake.add_record("line_items", {"name": "NB-TEST probe line blank", "price": "10", "quantity": "1"})}
    return ids


def test_first_run_creates_every_quote_and_line_and_sets_the_currency(paths, case_list):
    fake = FakeHubSpot()
    step_seed.run(fake)
    quotes = [r for r in fake.records["quotes"].values()]
    assert len(quotes) == len(case_list) == 44
    assert all(q["hs_title"].startswith("NB-TEST ") for q in quotes)
    wanted = {f"NB-TEST {c['id']}": c["quote"]["currency"] for c in case_list}
    assert {q["hs_title"]: q["hs_currency"] for q in quotes} == wanted      # set on every quote, never blank
    assert all(wanted.values()) and set(wanted.values()) == {"EUR", "USD"}
    lines = sum(len(c["quote"]["line_items"]) for c in case_list)
    assert len(fake.records["line_items"]) == lines
    assert sum(len(v) for v in fake.links.values()) == lines
    state = json.loads((paths / "state" / "seed.json").read_text())
    assert set(state["cases"]) == {c["id"] for c in case_list}
    summary = json.loads((paths / "results" / "seed.json").read_text())
    assert summary["quotes_created"] == 44 and summary["lines_created"] == lines and summary["cases"] == 44
    assert summary["by_category"]["term_edge"] == 12 and summary["failures"] == []
    assert set(summary) >= {"associations_created", "skipped_cases"}      # counts only: no IDs in the summary
    assert not any(str(i) in json.dumps(summary) for i in fake.records["quotes"])


def test_a_second_run_creates_nothing(paths):
    fake = FakeHubSpot()
    step_seed.run(fake)
    before_state = (paths / "state" / "seed.json").read_text()
    fake.calls.clear()
    step_seed.run(fake)
    assert creates(fake) == []
    assert (paths / "state" / "seed.json").read_text() == before_state
    summary = json.loads((paths / "results" / "seed.json").read_text())
    assert summary["quotes_created"] == summary["lines_created"] == summary["associations_created"] == 0
    assert summary["quotes_existing"] == 44
    assert not any(p.endswith("/search") for _, p in fake.calls)         # state was enough, no search


def test_lost_state_adopts_the_records_by_exact_title_and_creates_nothing(paths):
    fake = FakeHubSpot()
    step_seed.run(fake)
    (paths / "state" / "seed.json").unlink()
    fake.calls.clear()
    step_seed.run(fake)
    assert creates(fake) == []
    assert json.loads((paths / "results" / "seed.json").read_text())["adopted_by_search"] == 44 + len(fake.records["line_items"])


def test_a_half_finished_case_is_completed_not_repeated(paths, case_list):
    fake = FakeHubSpot()
    step_seed.run(fake)
    case = next(c for c in case_list if len(c["quote"]["line_items"]) == 2)
    quote_id = json.loads((paths / "state" / "seed.json").read_text())["cases"][case["id"]]["quote_id"]
    removed = fake.links[quote_id].pop()                  # the association of the second line was lost
    fake.calls.clear()
    step_seed.run(fake)
    assert creates(fake) == [("PUT", f"/crm/v4/objects/line_items/{removed}/associations/default/quotes/{quote_id}")]


def test_seed_never_deletes_updates_or_touches_records_it_did_not_name(paths):
    fake = FakeHubSpot()
    existing = probe_records(fake)
    snapshot = json.dumps(fake.records, sort_keys=True)
    step_seed.run(fake)                                   # the fake raises on PATCH and DELETE
    assert not [m for m, _ in fake.calls if m in ("DELETE", "PATCH")]
    for obj, record_id in (("quotes", existing["probe_quote"]), ("quotes", existing["other_quote"]),
                           ("line_items", existing["probe_line"])):
        assert record_id in fake.records[obj]
    assert not any(record_id in path for _, path in fake.calls for record_id in existing.values() if "associations" in path)
    before = json.loads(snapshot)
    for obj in before:
        for record_id, props in before[obj].items():
            assert fake.records[obj][record_id] == props
    assert fake.links.keys().isdisjoint(existing.values())
    assert all(name.startswith("NB-TEST ") for _, _, name in fake.created)
    assert not any(name.startswith("NB-TEST probe") for _, _, name in fake.created)


def test_the_guard_refuses_a_name_that_is_not_nb_test():
    with pytest.raises(Abort):
        step_seed.Seeder.owned("Customer renewal 2027")
    with pytest.raises(Abort):
        step_seed.Seeder.owned("NB-TESTING")
    assert step_seed.Seeder.owned("NB-TEST ex01") == "NB-TEST ex01"


def test_two_records_with_the_same_title_stop_the_run_and_write_nothing_for_it(paths):
    fake = FakeHubSpot()
    fake.add_record("quotes", {"hs_title": "NB-TEST ex01-auto-approved-standard"})
    fake.add_record("quotes", {"hs_title": "NB-TEST ex01-auto-approved-standard"})
    with pytest.raises(Abort):
        step_seed.run(fake)
    assert creates(fake) == []


def test_missing_properties_stop_the_run_before_anything_is_created(paths):
    names = FakeHubSpot().properties
    names["quotes"] = names["quotes"] - {"nb_required_approver", "nb_ru_annual_list"}
    fake = FakeHubSpot(properties=names)
    with pytest.raises(Abort) as stop:
        step_seed.run(fake)
    assert "never be calculated" in str(stop.value)
    assert fake.writes() == [] and not fake.records["quotes"]


def test_the_gate_can_be_lifted_only_by_the_switch(paths, monkeypatch):
    names = FakeHubSpot().properties
    names["quotes"] = names["quotes"] - {"nb_required_approver"}
    assert step_seed.ALLOW_SEED_WITHOUT_QUOTE_CALCULATIONS is False
    monkeypatch.setattr(step_seed, "ALLOW_SEED_WITHOUT_QUOTE_CALCULATIONS", True)
    fake = FakeHubSpot(properties=names)
    step_seed.run(fake)
    assert len(fake.records["quotes"]) == 44


def test_two_failed_cases_in_a_row_stop_the_run_and_the_job_fails(paths):
    fake = FakeHubSpot()
    fake.fail_on = [("POST", "/crm/v3/objects/quotes")]
    with pytest.raises(HubSpotError):
        step_seed.run(fake)
    assert len([c for c in fake.calls if c == ("POST", "/crm/v3/objects/quotes")]) == 2
    summary = json.loads((paths / "results" / "seed.json").read_text())
    assert len(summary["failures"]) == 2 and summary["cases"] == 44          # the category counts cover the whole list


def test_a_line_that_is_not_associated_after_the_call_fails_the_case(paths):
    fake = FakeHubSpot()
    original = fake.request

    def drop_associations(method, path, **kwargs):
        if method == "PUT":
            fake.calls.append((method, path))
            return {}
        return original(method, path, **kwargs)
    fake.request = drop_associations
    with pytest.raises(HubSpotError):
        step_seed.run(fake)
    assert len(json.loads((paths / "results" / "seed.json").read_text())["failures"]) == 2
