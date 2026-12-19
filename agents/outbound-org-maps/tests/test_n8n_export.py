"""The n8n export is clean and connected, and its page says only what is true of it."""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "n8n"
sys.path.insert(0, str(HERE))

import check_export  # noqa: E402

WF = check_export.load()
README = (HERE / "README.md").read_text(encoding="utf-8")


def test_the_export_has_no_problems_and_every_node_is_reached_from_a_trigger():
    assert check_export.problems(WF) == []
    assert check_export.unreachable(WF) == []


def test_each_removed_item_is_caught_if_it_comes_back():
    cases = {
        "top-level 'id'": {**WF, "id": "abc"},
        "versionId": {**WF, "versionId": "abc"},
        "instanceId": {**WF, "meta": {"instanceId": "abc"}},
        "pinned data": {**WF, "pinData": {"Breeze signal": [{"json": {}}]}},
        "marked active": {**WF, "active": True},
    }
    for expected, changed in cases.items():
        assert any(expected in p for p in check_export.problems(changed)), expected
    for field, expected in (("webhookId", "webhookId"), ("credentials", "credentials block")):
        nodes = [dict(n) for n in WF["nodes"]]
        nodes[0][field] = {"x": {"id": "1", "name": "real"}}
        assert any(expected in p for p in check_export.problems({**WF, "nodes": nodes})), field


def test_an_address_or_email_that_is_not_expected_is_caught():
    nodes = json.loads(json.dumps(WF["nodes"]))
    nodes[0]["parameters"]["note"] = "send to ops@clearwell-technical.example via https://hooks.clearwell-technical.example/x"
    found = check_export.problems({**WF, "nodes": nodes})
    assert any("unexpected address" in p for p in found) and any("email" in p for p in found)


def test_a_broken_connection_and_an_orphan_node_are_caught():
    broken = json.loads(json.dumps(WF))
    broken["connections"]["QA check"]["main"][0][0]["node"] = "Nowhere"
    assert any("does not exist" in p for p in check_export.problems(broken))
    assert "QA passed?" in check_export.unreachable(broken)


def test_the_counts_on_the_page_match_the_export():
    s = check_export.summary(WF)
    assert (s["nodes"], s["notes"], s["triggers"], s["code_nodes"]) == (22, 5, 2, 3)
    assert "22 nodes and 5 notes" in README
    assert "The three code steps" in README


def test_every_node_named_on_the_page_exists_and_every_working_node_is_named():
    names = {n["name"] for n in WF["nodes"] if not n["type"].endswith("stickyNote")}
    table = README.split("## The workflow, section by section")[1].split("## The QA step")[0]
    for name in names:
        assert name.replace(" (webhook)", "") in table, name


def test_the_rules_on_the_page_are_the_rules_in_the_code():
    rules = next(n for n in WF["nodes"] if n["name"] == "Suppression rules")["parameters"]["jsCode"]
    order = re.findall(r"reason = '(\w+)'", rules)
    assert order == ["no_account", "customer", "open_deal", "do_not_contact", "alerted_last_14_days", "signal_too_old"]
    assert "no matching account, customer, open deal, do not contact, alerted in the last 14 days, signal older than 30 days" in README
    assert "< 14" in rules and "> 30" in rules
    qa = next(n for n in WF["nodes"] if n["name"] == "QA check")["parameters"]["jsCode"]
    assert "words < 40 || words > 120" in qa and "40 to 120 words" in README
    for code in ("length_", "number_not_in_inputs:", "first_contact_not_in_apollo", "invented_person:", "banned_phrase"):
        assert code in qa and code in README, code


def test_the_page_says_what_has_and_has_not_run():
    for phrase in ("2 manual test runs on 16 December 2026", "pinned sample data", "No credentials are attached", "The workflow is inactive", "Nothing has run against live systems"):
        assert phrase in README, phrase
    assert not any("credentials" in n for n in WF["nodes"]) and WF["active"] is False


def test_the_custom_fields_listed_are_the_ones_the_workflow_uses():
    text = json.dumps(WF)
    listed = re.findall(r"`(\w+)`", README.split("needs nine custom company fields")[1].split("\n")[0])
    assert len(listed) == 9
    for field in listed:
        assert field in text, field


def test_the_screenshots_exist_and_the_first_one_is_near_the_top():
    shots = re.findall(r"\(screenshots/([\w-]+\.png)\)", README)
    assert sorted(set(shots)) == ["canvas.png", "draft-approval-write-back.png", "test-run.png"]
    for name in set(shots):
        assert (HERE / "screenshots" / name).stat().st_size > 50_000
    assert README.index("screenshots/canvas.png") < README.index("## How it relates to the build above")


def test_the_sample_signal_on_the_page_is_valid_and_invented():
    block = re.search(r"```json\n(.*?)\n```", README, re.S).group(1)
    signal = json.loads(block)
    assert signal["domain"].endswith(".example") and set(signal) == {"domain", "signal_type", "source", "detail", "seen_at"}


def test_the_account_search_asks_for_every_field_the_suppression_rules_read():
    nodes = {n["name"]: n for n in WF["nodes"]}
    asked = set(nodes["HubSpot: find account"]["parameters"]["options"]["properties"])
    read = set(re.findall(r"acct\.([a-z_]+)", nodes["Suppression rules"]["parameters"]["jsCode"]))
    assert read and read <= asked, read - asked
    assert nodes["HubSpot: find account"]["parameters"]["limit"] == 1


def test_the_stakeholder_search_asks_for_senior_people_without_a_title_keyword():
    body = next(n for n in WF["nodes"] if n["name"] == "Apollo: stakeholders")["parameters"]["jsonBody"]
    assert "person_seniorities" in body and "q_keywords" not in body
