"""The three Code nodes hold the rules of the play. These tests run their JavaScript, as exported, outside n8n."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "n8n"
WORKFLOW = json.loads((HERE / "workflow.json").read_text(encoding="utf-8"))
NODE = shutil.which("node")
NOW = "2026-12-16T09:00:00.000Z"

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is needed to run the Code nodes")


def run(node_name, items, nodes=None):
    node = next(n for n in WORKFLOW["nodes"] if n["name"] == node_name)
    payload = {
        "code": node["parameters"]["jsCode"],
        "mode": node["parameters"].get("mode", "runOnceForAllItems"),
        "items": [{"json": item} for item in items],
        "nodes": nodes or {},
        "now": NOW,
    }
    done = subprocess.run([NODE, str(HERE / "run_code_node.js")], input=json.dumps(payload), capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return [row["json"] for row in json.loads(done.stdout)]


# Normalise signal

SIGNAL = {"domain": "Clearwell-Technical.example ", "signal_type": "new_hire", "detail": "Joss Parrin joined as Head of Field Operations", "seen_at": "2026-12-15T09:12:00.000Z"}


def test_a_webhook_signal_gets_one_shape_and_a_lower_case_domain():
    out = run("Normalise signal", [{"body": SIGNAL}])
    assert out == [{"domain": "clearwell-technical.example", "signal_type": "new_hire", "source": "breeze", "detail": SIGNAL["detail"], "seen_at": SIGNAL["seen_at"]}]


@pytest.mark.parametrize("missing", ["domain", "signal_type"])
def test_a_signal_without_a_domain_or_a_type_is_dropped(missing):
    body = {**SIGNAL, missing: ""}
    assert run("Normalise signal", [{"body": body}]) == []


def test_each_news_result_of_the_daily_sweep_becomes_its_own_signal_for_that_account():
    sweep = {"results": [{"title": "Clearwell opens a second depot", "publishedDate": "2026-12-15"}, {"title": "Clearwell hires 40 engineers", "publishedDate": "2026-12-14"}]}
    accounts = [{"properties": {"name": "Clearwell Technical Services", "domain": "Clearwell-Technical.example"}}]
    out = run("Normalise signal", [sweep], {"HubSpot: target accounts": accounts})
    assert [(s["domain"], s["signal_type"], s["source"], s["detail"]) for s in out] == [
        ("clearwell-technical.example", "news", "exa", "Clearwell opens a second depot"),
        ("clearwell-technical.example", "news", "exa", "Clearwell hires 40 engineers"),
    ]


# Suppression rules

NORMALISED = {"domain": "clearwell-technical.example", "signal_type": "new_hire", "source": "breeze", "detail": SIGNAL["detail"], "seen_at": "2026-12-15T09:12:00.000Z"}
ACCOUNT = {"id": "48211907", "properties": {"name": "Clearwell Technical Services", "lifecyclestage": "lead", "hs_num_open_deals": "0", "hubspot_owner_id": "7104", "outbound_do_not_contact": "false", "last_signal_alert_at": None}}


def suppress(account, signal=None):
    return run("Suppression rules", [account], {"Normalise signal": [signal or NORMALISED]})[0]


def account(**changes):
    return {**ACCOUNT, "properties": {**ACCOUNT["properties"], **changes}}


def test_a_clean_target_account_goes_through_with_its_owner():
    out = suppress(ACCOUNT)
    assert (out["suppressed"], out["suppress_reason"]) == (False, None)
    assert (out["account_id"], out["account_name"], out["owner_id"]) == ("48211907", "Clearwell Technical Services", "7104")


@pytest.mark.parametrize(
    "found, reason",
    [
        ({}, "no_account"),
        (account(lifecyclestage="customer"), "customer"),
        (account(hs_num_open_deals="2"), "open_deal"),
        (account(outbound_do_not_contact="true"), "do_not_contact"),
        (account(last_signal_alert_at="2026-12-06T09:00:00.000Z"), "alerted_last_14_days"),
    ],
)
def test_each_suppression_rule_stops_the_signal_and_gives_its_reason(found, reason):
    out = suppress(found)
    assert (out["suppressed"], out["suppress_reason"]) == (True, reason)


def test_the_shape_the_domain_search_really_returns_is_read_the_same_way():
    legacy = {"companyId": 48211907, "properties": {k: {"value": v, "timestamp": 1765875120000} for k, v in ACCOUNT["properties"].items()}}
    assert suppress(legacy) == suppress(ACCOUNT)
    customer = {**legacy, "properties": {**legacy["properties"], "lifecyclestage": {"value": "customer"}}}
    assert suppress(customer)["suppress_reason"] == "customer"


def test_an_alert_15_days_ago_no_longer_suppresses():
    assert suppress(account(last_signal_alert_at="2026-12-01T08:00:00.000Z"))["suppressed"] is False


def test_a_signal_older_than_30_days_is_dropped_as_stale():
    old = {**NORMALISED, "seen_at": "2026-11-10T09:00:00.000Z"}
    assert suppress(ACCOUNT, old)["suppress_reason"] == "signal_too_old"


def test_the_first_rule_that_hits_wins():
    both = account(lifecyclestage="customer", hs_num_open_deals="3", outbound_do_not_contact="true")
    assert suppress(both)["suppress_reason"] == "customer"


# QA check

PEOPLE = {"people": [{"name": "Marta Okafor", "title": "Chief Operating Officer"}, {"name": "Ilse Brandt", "title": "Executive Assistant to the COO"}, {"name": "Joss Parrin", "title": "Head of Field Operations"}]}
NEWS = {"results": [{"title": "Clearwell opens a second depot", "highlights": ["The company plans to add 40 engineers next year."]}]}
DRAFT = (
    "Hello Ilse, the news that Joss Parrin has joined Clearwell as Head of Field Operations caught our eye. "
    "New leaders of field teams often look again at how jobs and shifts are planned in their first months. "
    "Would Marta be open to a short conversation about how teams like hers plan engineers across depots? "
    "A short reply with a good time is all that is needed."
)
BRIEF = {
    "account_summary": "Field service firm. Hired a Head of Field Operations this week.",
    "org_map": [{"name": "Marta Okafor", "title": "Chief Operating Officer", "role": "decision maker"}, {"name": "Ilse Brandt", "title": "Executive Assistant to the COO", "role": "entry point"}],
    "first_contact": {"name": "Ilse Brandt", "title": "Executive Assistant to the COO", "why": "Assistant of the most senior relevant stakeholder."},
    "draft_message": DRAFT,
}


def qa(**changes):
    earlier = {"Suppression rules": [{**NORMALISED, "account_name": "Clearwell Technical Services"}], "Apollo: stakeholders": [PEOPLE], "Exa: account research": [NEWS]}
    return run("QA check", [{"output": {**BRIEF, **changes}}], earlier)[0]


def test_a_draft_built_only_from_the_inputs_passes():
    out = qa()
    assert (out["qa_passed"], out["qa_fails"]) == (True, [])
    assert out["draft_message"] == DRAFT


def test_a_number_that_is_in_the_inputs_is_allowed_and_one_that_is_not_fails():
    assert qa(draft_message=DRAFT + " We read that 40 engineers will join.")["qa_passed"] is True
    out = qa(draft_message=DRAFT + " Teams like yours save 23% of planner time.")
    assert out["qa_passed"] is False and "number_not_in_inputs:23%" in out["qa_fails"]


def test_a_draft_that_is_too_short_or_too_long_fails_with_its_word_count():
    assert qa(draft_message="Hello Ilse, can we talk?")["qa_fails"] == ["length_5"]
    long = " ".join(["word"] * 121)
    assert "length_121" in qa(draft_message=long)["qa_fails"]


def test_a_first_contact_who_is_not_in_the_stakeholder_list_fails():
    out = qa(first_contact={"name": "Dana Whitlock", "title": "Chief Executive Officer", "why": ""})
    assert "first_contact_not_in_apollo" in out["qa_fails"]


def test_a_person_in_the_org_map_who_is_not_in_the_inputs_fails():
    out = qa(org_map=BRIEF["org_map"] + [{"name": "Tom Reyes", "title": "VP Product", "role": "influencer"}])
    assert "invented_person:Tom Reyes" in out["qa_fails"]


def test_a_banned_phrase_fails():
    assert "banned_phrase" in qa(draft_message=DRAFT + " I hope this finds you well.")["qa_fails"]


def test_the_number_check_is_a_text_match_and_so_a_short_number_can_slip_through():
    """A known weakness, pinned so the README stays true: '4' passes because '40' is in the inputs."""
    assert qa(draft_message=DRAFT + " We can show this in 4 steps.")["qa_passed"] is True
