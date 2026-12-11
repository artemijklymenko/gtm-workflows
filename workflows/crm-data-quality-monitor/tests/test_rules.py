from pathlib import Path

import pytest
import yaml

from dqmon.config import InputError
from dqmon.rules import check_rules, load_rules

BUILD = Path(__file__).resolve().parent.parent


def test_catalogue_loads_and_is_complete():
    rules = load_rules()
    assert len(rules) >= 25
    for r in rules.values():
        assert r["breaks"], r["id"]
        assert r["prevention"]


def test_every_object_is_covered():
    objs = {r["object"] for r in load_rules().values()}
    assert objs == {"account", "contact", "deal", "enrolment"}


def test_auto_fix_rules_are_the_safe_five():
    auto = sorted(r["id"] for r in load_rules().values() if r["auto_fix"])
    assert auto == ["ACC-CITY-FORMAT", "ACC-COUNTRY-VARIANT", "ACC-INDUSTRY-VARIANT", "CON-COUNTRY-VARIANT", "CON-EMAIL-FORMAT"]


def test_possible_duplicates_do_not_count_in_score():
    r = load_rules()
    assert not r["ACC-DUP-POSSIBLE"]["counts_in_score"]
    assert not r["CON-DUP-POSSIBLE"]["counts_in_score"]


def test_forecast_example_names_the_build():
    r = load_rules()["DEAL-CLOSE-DATE-PAST"]
    assert r["breaks"][0]["build"] == "forecast-and-pipeline"


@pytest.mark.parametrize("field", ["severity", "owner_role", "breaks", "fix"])
def test_missing_field_is_reported(field):
    rules = yaml.safe_load(open(BUILD / "rules.yaml"))["rules"]
    del rules[0][field]
    assert any(field in p for p in check_rules(rules))


def test_bad_build_name_and_duplicate_id_are_reported():
    rules = yaml.safe_load(open(BUILD / "rules.yaml"))["rules"]
    rules[0]["breaks"] = [{"build": "invented-thing", "effect": "x"}]
    rules.append(dict(rules[1]))
    p = " ".join(check_rules(rules))
    assert "unknown build" in p and "duplicate id" in p


def test_missing_catalogue_is_a_clear_error(tmp_path):
    with pytest.raises(InputError):
        load_rules(tmp_path / "nope.yaml")


def test_named_builds_exist_in_repo():
    from dqmon.config import repo_root
    from dqmon.rules import KNOWN_BUILDS
    root = repo_root()
    for b in KNOWN_BUILDS:
        if b == "this build":
            continue
        assert (root / b).exists() or (root / "workflows" / b).exists() or (root / "agents" / b).exists(), b
