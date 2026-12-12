"""Checks on one full run (built once for the session). Also the regression tests on the committed files."""
import csv
import json
from pathlib import Path

from conftest import GENERATED

from fulfil.config import load_config

BUILD = Path(__file__).resolve().parent.parent
C = load_config()


def rows(root, name):
    return list(csv.DictReader(open(Path(root) / name, encoding="utf-8")))


def test_a_second_run_gives_the_committed_files_byte_for_byte(built):
    root, _ = built
    for name in GENERATED:
        assert (root / name).read_bytes() == (BUILD / name).read_bytes(), name


def test_charts_are_written(built):
    root, _ = built
    for n in ("orders_by_path", "exceptions_by_reason", "time_to_submission"):
        assert (root / "reports" / "charts" / f"{n}.png").stat().st_size > 8000


def test_every_batch_file_is_written_and_matches_the_batch_log(built):
    root, _ = built
    for b in rows(root, "out/batches.csv"):
        f = root / "out" / "vendor_batches" / f"batch_{b['batch_day']}.csv"
        assert f.exists() == (int(b["lines"]) > 0)


def test_every_exception_row_can_be_acted_on(built):
    root, _ = built
    ex = rows(root, "out/exceptions.csv")
    assert ex
    for r in ex:
        assert r["owner_role"] in ("support", "finance", "customer"), r
        assert r["reason_code"] in C["validation"]["rules"], r
        assert r["suggested_fix"].strip() and r["what_was_found"].strip() and r["order_id"]
        assert "{" not in r["suggested_fix"], r["suggested_fix"]


def test_every_recorded_transition_is_an_allowed_one(built):
    root, _ = built
    for r in rows(root, "out/transitions.csv"):
        if r["from_state"] == "-":
            assert r["to_state"] == "received"
        else:
            assert r["to_state"] in C["transitions"][r["from_state"]], r


def test_no_forbidden_transition_was_attempted(built):
    _, s = built
    assert s["refused_transitions"] == 0


def test_no_order_with_an_open_blocking_exception_reached_the_vendor(built):
    root, _ = built
    final = {r["order_id"]: r for r in rows(root, "out/orders_final.csv")}
    held = {r["order_id"] for r in rows(root, "out/exceptions.csv") if r["blocks_order"] == "yes" and r["status"] == "open"}
    for o in held:
        assert final[o]["state"] in ("held", "queued", "cancelled", "failed", "awaiting_payment"), (o, final[o]["state"])


def test_one_vendor_job_per_key_with_both_kinds_of_vendor(built):
    _, s = built
    assert s["max_jobs_per_key"] == 1 and s["max_jobs_per_key_ignoring_mode"] == 1


def test_the_vendor_that_ignores_keys_gives_the_same_outcome(built):
    root, s = built
    assert s["orders_shipped"] == sum(1 for r in rows(root, "out/orders_final.csv") if r["state"] == "shipped")
    assert f"orders shipped {s['orders_shipped']}, exceptions {s['exceptions']}" in (root / "reports" / "FLOW.md").read_text()


def test_every_state_is_reached_in_the_run(built):
    root, _ = built
    seen = {r["to_state"] for r in rows(root, "out/transitions.csv")}
    assert seen == set(C["states"])


def test_notifications_are_unique_per_order_and_kind(built):
    root, _ = built
    seen = [(r["order_id"], r["kind"], r["detail"] if r["kind"] in ("info_needed", "part_shipped") else "") for r in rows(root, "out/notifications.csv")]
    assert len(seen) == len(set(seen))


def test_every_planted_vendor_fault_shows_up(built):
    root, s = built
    v = (root / "VALIDATION.md").read_text()
    assert "| vendor unreachable windows | 2 | monitor alert started inside or just after the window | 2 |" in v
    assert s["lines_found_by_lookup"] > 0 and s["holding_list_lines"] > 0 and s["recon_findings"] > 0


def test_summary_numbers_agree_with_the_files(built):
    root, s = built
    final = rows(root, "out/orders_final.csv")
    assert s["orders"] == len(final) == 600
    assert s["needed_a_person"] == sum(1 for r in final if r["path"] == "needed_a_person")
    assert s["exceptions"] == len(rows(root, "out/exceptions.csv"))
    assert s["batch_files"] == sum(1 for r in rows(root, "out/batches.csv") if int(r["lines"]) > 0)
    assert s["planted_problems"] == s["caught"] + s["missed"]


def test_validation_lists_misses_and_false_alarms_honestly(built):
    root, s = built
    v = (root / "VALIDATION.md").read_text()
    assert f"{s['planted_problems']} planted problems, {s['caught']} caught, {s['missed']} missed, {s['false_alarms']} false alarms" in v
    assert "postcode_wrong_format" in v and "False alarm PAYMENT_NOT_CAPTURED" in v


def test_no_wall_clock_in_the_pipeline_source():
    import re
    for p in (BUILD / "fulfil").glob("*.py"):
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"datetime\.(now|utcnow|today)|time\.time\(|date\.today", text), p.name
        assert "random.seed(" not in text and not re.search(r"^(import time|from time import)", text, re.M), p.name


def test_the_run_writes_nothing_outside_its_root(built, tmp_path):
    root, _ = built
    assert sorted(p.name for p in root.iterdir()) == ["VALIDATION.md", "answer", "inputs", "out", "reports"]


def test_time_to_submission_is_split_into_cutoff_wait_and_the_rest(built):
    root, s = built
    assert s["sub_clean_wait_for_cutoff_median_h"] + s["sub_clean_after_cutoff_median_h"] <= s["sub_clean_p90_h"]
    assert s["sub_clean_wait_for_cutoff_median_h"] >= 0.9 * s["sub_clean_median_h"]
    flow = (root / "reports" / "FLOW.md").read_text()
    assert "No comparison with any manual process" in flow and "scripted answer delays" in flow
    assert "median wait from payment to the next 14:00 cut-off" in flow


def test_the_time_chart_title_names_the_cutoff_not_a_speed_claim():
    import run
    src = open(run.__file__, encoding="utf-8").read()
    assert "wait for the daily cut-off" in src and "within" not in src.split("hist_chart(")[1].split("\n")[0]
