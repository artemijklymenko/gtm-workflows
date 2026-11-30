"""Shadow mode: the score is computed and logged, and never reaches a reviewer, a brief or the CRM."""
import json
import re
from acctscore import queue as q
from acctscore.config import load_config
from acctscore.crm import write_approved
from acctscore.model_interface import build_facts, facts_block, render_prompts, standin_writer
from acctscore.pipeline import make_proposal
from acctscore.review_cli import main as cli, render
from acctscore.shadow import EXPERIMENTAL_LABEL, read_shadow, rubric_version

CFG = load_config()
RUBRIC = {"reviewed_by": "t", "size_in_segment_cuts": {"S": [100, 500]}, "tiers": {"A_min": 5, "C_max": -5},
          "attributes": {"current_tooling": {"spreadsheets": {"points": 6}}}}
ACCT = {"account_id": "A1", "name": "Testco Works", "segment_id": "S", "industry": "Courier Services",
        "country": "Spain", "employees": 300, "field_workers": 120, "number_of_sites": 4,
        "current_tooling": "spreadsheets", "hiring_field_staff": "yes"}
REV = "mina.okafor"
LEAK = re.compile(r"\btier\b|\bscore\b|\bfit_|fit tier|fit score", re.I)


def prop():
    return make_proposal(ACCT, RUBRIC, CFG, {"S": "Logistics Mid-Market"}, "2026-11-30")


def walk(x):
    """Every key and every string in a nested structure."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk(v)
    elif isinstance(x, str):
        yield x


def test_no_tier_or_score_in_fields_to_write_or_brief_or_facts():
    p = prop()
    assert p["shadow"]["tier"] == "A" and p["shadow"]["score"] == 6        # the rubric did run
    for part in ("fields_to_write", "brief", "facts"):
        leaks = [t for t in walk(p[part]) if LEAK.search(t)]
        assert not leaks, (part, leaks)


def test_no_tier_or_score_in_prompts_or_brief_schema():
    system, user = render_prompts(prop()["facts"], CFG)
    assert not LEAK.search(system) and not LEAK.search(user)
    assert "why_this_tier" not in user and "why_this_tier" not in facts_block(prop()["facts"])


def test_no_tier_or_score_survives_approval_and_crm_write(tmp_path):
    d = tmp_path / "queue"
    q.submit(d, prop())
    q.approve(d, "P-A1", REV, CFG)
    rec = write_approved(d, "P-A1", tmp_path / "crm.json", CFG)
    assert not [t for t in walk(rec) if LEAK.search(t)]


def test_shadow_log_has_account_date_and_rubric_version(tmp_path):
    d = tmp_path / "queue"
    q.submit(d, prop())
    (rec,) = read_shadow(d, CFG)
    assert rec["account_id"] == "A1" and rec["date"] == "2026-11-30"
    assert rec["rubric_version"] == rubric_version(RUBRIC) and rec["tier"] == "A" and rec["score"] == 6
    assert rubric_version(dict(RUBRIC, tiers={"A_min": 4, "C_max": -5})) != rec["rubric_version"]


def test_reviewer_does_not_see_shadow_by_default_and_sees_a_labelled_block_if_switched_on():
    p = prop()
    assert CFG["shadow"]["show_to_reviewer"] is False
    off = render("pending", p, CFG)
    assert EXPERIMENTAL_LABEL not in off and "tier" not in off.lower()
    on_cfg = dict(CFG, shadow=dict(CFG["shadow"], show_to_reviewer=True))
    on = render("pending", p, on_cfg)
    assert EXPERIMENTAL_LABEL in on and "Rubric tier A" in on
    # even when shown, the block is outside the fields that would be written
    assert "Rubric tier" not in json.dumps(p["fields_to_write"])
