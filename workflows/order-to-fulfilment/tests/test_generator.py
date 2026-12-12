import builtins
import csv
import io
import json
import re
import shutil
from collections import Counter
from pathlib import Path

import pytest
from fulfil import sim
from fulfil.gen_inputs import generate

from helpers import cfg

BUILD = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def gen(tmp_path_factory):
    d = tmp_path_factory.mktemp("gen")
    c = cfg()
    g = generate(c, d / "in", d / "ans")
    return d, c, g


def test_generation_is_deterministic(gen, tmp_path):
    d, c, _ = gen
    generate(c, tmp_path / "in", tmp_path / "ans")
    for sub in ("in", "ans"):
        for f in sorted((d / sub).iterdir()):
            assert f.read_bytes() == (tmp_path / sub / f.name).read_bytes(), f.name


def test_files_written(gen):
    d, _, _ = gen
    assert sorted(p.name for p in (d / "in").iterdir()) == ["catalogue.csv", "order_events.jsonl", "resolutions.jsonl", "stock_levels.csv", "vendor_faults.json"]
    assert (d / "ans" / "planted.csv").exists()


def test_about_600_orders_over_three_months(gen):
    d, c, _ = gen
    evs = [json.loads(l) for l in open(d / "in" / "order_events.jsonl")]
    created = [e for e in evs if e["type"] == "order_created"]
    assert len({e["order_id"] for e in created}) == c["generator"]["orders"] == 600
    days = sorted(e["occurred_at"][:10] for e in created)
    assert days[0] >= "2026-09-01" and days[-1] <= "2026-12-01"


def test_planted_counts_match_the_config(gen):
    d, c, _ = gen
    rows = list(csv.DictReader(open(d / "ans" / "planted.csv")))
    n = Counter(r["kind"] for r in rows)
    for kind in ("paid_twice", "payment_not_captured", "name_too_long", "photo_ref_missing", "personalisation_mismatch", "out_of_stock", "customs_missing", "country_not_shipped", "edit_after_submission", "cancel_after_submission", "duplicate_staff_no"):
        assert n[kind] == c["generator"]["planted"][kind], kind
    assert n["duplicate_event"] == c["generator"]["planted"]["duplicate_events"]


def test_events_can_arrive_twice_and_out_of_order(gen):
    d, _, _ = gen
    evs = [json.loads(l) for l in open(d / "in" / "order_events.jsonl")]
    ids = Counter(e["event_id"] for e in evs)
    assert sum(1 for v in ids.values() if v > 1) == 30
    first = {}
    early = 0
    for e in evs:
        if e["type"] == "order_created":
            first[e["order_id"]] = e["received_at"]
    for e in evs:
        if e["type"] != "order_created" and e["received_at"] < first[e["order_id"]]:
            early += 1
    assert early >= 25


def test_orders_link_to_existing_accounts_where_possible(gen):
    d, _, _ = gen
    accounts = {r["account_id"] for r in csv.DictReader(open(BUILD.parent.parent / "data" / "out" / "accounts.csv"))}
    refs = [json.loads(l)["payload"].get("customer_ref") for l in open(d / "in" / "order_events.jsonl") if '"order_created"' in l]
    linked = sum(1 for r in refs if r in accounts)
    assert linked > 0.7 * len(refs)
    assert sum(1 for r in refs if r and r not in accounts) >= 4


def test_borderline_cases_are_planted_on_both_sides_of_a_rule(gen):
    d, _, _ = gen
    kinds = {r["kind"] for r in csv.DictReader(open(d / "ans" / "planted.csv"))}
    assert {"name_at_limit", "name_padded_ok", "late_payment", "postcode_wrong_format", "skip_name_case", "benign_edit", "stale_edit"} <= kinds


def test_vendor_fault_plan_has_every_fault_the_brief_names(gen):
    d, _, _ = gen
    plan = json.load(open(d / "in" / "vendor_faults.json"))
    assert plan["unreachable"] and plan["file_truncated_days"] and plan["lost_response_days"] and plan["partial"] and plan["overship"] and plan["dup_tracking"] and plan["dup_update_orders"] and plan["ghost_jobs"] and plan["unreadable_photo_refs"]


# ---- the pipeline never reads the answer key
def test_no_pipeline_module_mentions_the_answer_key():
    """Only the generator (which writes it) and the validation report (which compares against it) may name the answer files."""
    allowed = {"validation.py", "gen_inputs.py"}
    pattern = re.compile(r"planted\.csv|answer/|\[.answer.\]|answer_dir|\"answer\"")
    for p in (BUILD / "fulfil").glob("*.py"):
        if p.name not in allowed:
            assert not pattern.search(p.read_text(encoding="utf-8")), p.name


def test_pipeline_runs_with_the_answer_folder_absent_and_never_opens_it(gen, tmp_path, monkeypatch):
    d, c, _ = gen
    shutil.copytree(d / "in", tmp_path / "in")
    opened = []
    real = builtins.open

    def spy(file, *a, **k):
        opened.append(str(file))
        return real(file, *a, **k)
    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    from datetime import timedelta
    sim.run(c, tmp_path / "in", tmp_path / "out", work_dir=tmp_path / "w", until=sim.dt(c["sim"]["start"]) + timedelta(days=4))
    assert opened and not [f for f in opened if "answer" in f or "planted" in f]
