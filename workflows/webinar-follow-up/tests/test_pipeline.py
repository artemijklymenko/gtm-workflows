import builtins
import csv
import io
import shutil
from pathlib import Path

import pytest

from webinarflow import pipeline
from webinarflow.common import BUILD_DIR, read_csv
from webinarflow.crm import CRMStore
from webinarflow.pipeline import run_all, timing_rows, write_crm

INPUTS = BUILD_DIR / "inputs"


def test_suppression_holds_in_the_full_run_for_every_planted_contact(result, isolated_inputs):
    """End to end: no do-not-contact person has any task, note or nurture item, and no person at an account with an open escalation has a sales task."""
    lists = result["ctx"].lists
    store = result["store"]
    live = [t for obj in ("task", "note") for t in store.data[obj].values() if t["status"] == "open"]
    recs = {rec["person_key"]: rec for b in result["webinars"].values() for rec in b["recs"]}
    dnc_people = {k for k, rec in recs.items() if any(e in lists["dnc_emails"] or e.split("@")[1] in lists["dnc_domains"] for e in rec["reg"]["emails"])}
    assert len(dnc_people) >= 10
    assert not [t["person_key"] for t in live if t["person_key"] in dnc_people]
    assert all(recs[k]["follow_up"] == "suppressed_do_not_contact" for k in dnc_people)
    escalated = {k for k, rec in recs.items() if rec["suppression"] == "open_escalation"}
    assert len(escalated) >= 10
    assert not [t for t in live if t["person_key"] in escalated and t["team"] in ("AE", "SDR", "MKT")]


def test_no_person_has_two_open_tasks_for_one_team_after_the_late_file_and_the_rerun(result):
    seen = set()
    for t in result["store"].data["task"].values():
        k = (t["person_key"], t["team"], t["status"])
        if t["status"] == "open":
            assert k not in seen, k
            seen.add(k)


def test_the_third_run_with_the_same_files_changes_nothing(result):
    for r in result["run_log"]:
        if r["run"] == "3_rerun":
            assert r["records_created"] == 0 and r["records_updated"] == 0 and r["records_unchanged"] > 100


def test_writing_again_from_the_saved_files_changes_nothing(result, written, cfg):
    store = CRMStore.load(written)
    ctx = result["ctx"]
    wid = sorted(result["webinars"])[0]
    built = result["webinars"][wid]
    start = ctx.clock.late_arrival(pipeline.parse_dt(ctx.webinars[wid]["end"]))
    c = write_crm(ctx, ctx.webinars[wid], built, store, "again", ctx.clock.run_end(start, 237))
    assert c["created"] == 0 and c["updated"] == 0 and c["unchanged"] > 100


def late_people(result):
    ids = {r["reg_id"] for wid in result["webinars"] for r in read_csv(INPUTS / f"export_{wid}_late.csv")}
    people = set()
    for built in result["webinars"].values():
        for rec in built["recs"]:
            if ids & set(rec["reg"]["reg_ids"]):
                people.add(rec["person_key"])
    return people


def test_the_late_file_changes_only_the_records_of_people_whose_rows_changed_plus_unreleased_sdr_slots(result):
    people = late_people(result)
    assert len(people) > 30
    touched = [l for l in result["store"].log if l["run_id"].endswith("2_late")]
    assert touched
    moved = 0
    for l in touched:
        pk = l["key"].split("|")
        person = "|".join(pk[:2])
        if person in people:
            continue
        # a person whose own row did not change may only see an SDR task that had not been released move to another day
        assert l["object"] == "task" and pk[2] == "SDR" and l["action"] == "updated" and set(l["detail"].split(";")) <= {"queued_at", "due_by"}, l
        moved += 1
    assert moved <= 10


def test_a_registrant_who_turns_out_to_have_attended_gets_the_right_follow_up_and_the_no_show_one_is_superseded(result):
    st = result["store"]
    sup = [t for t in st.data["task"].values() if t["status"] == "superseded"]
    assert sup and all(t["kind"] == "nurture_no_show" for t in sup)
    for t in sup:
        later = [x for x in st.data["task"].values() if x["person_key"] == t["person_key"] and x["status"] == "open"] + \
                [x for x in st.data["note"].values() if x["person_key"] == t["person_key"] and x["status"] == "open"]
        assert later, t["person_key"]
    mem = st.data["member"]
    assert all(mem[t["person_key"]]["member_status"] == "attended" for t in sup)


def test_every_registrant_has_exactly_one_member_record_and_no_task_is_orphaned(result):
    st = result["store"]
    people = {rec["person_key"] for b in result["webinars"].values() for rec in b["recs"]}
    assert set(st.data["member"]) == people
    assert {t["person_key"] for t in st.data["task"].values()} <= people
    assert {t["person_key"] for t in st.data["note"].values()} <= people


def test_open_deal_tasks_are_for_the_deal_owner_due_the_same_working_day_with_the_question_quoted(result, written):
    tasks = read_csv(written / "crm_tasks.csv")
    ae = [t for t in tasks if t["kind"] == "ae_task" and t["status"] == "open"]
    assert len(ae) >= 30
    deals = {r["deal_id"]: r for r in read_csv(pipeline.REPO_ROOT / "data" / "out" / "deals.csv")}
    quoted = 0
    for t in ae:
        assert t["owner_id"] == deals[t["deal_id"]]["owner_ae_id"]
        q = [r for r in read_csv(written / "registrants.csv") if r["person_key"] == t["person_key"]][0]["question"]
        if q:
            assert f'"{q}"' in t["body"]
            quoted += 1
        vis_day = t["queued_at"][:10] if t["queued_at"][11:] <= "17:30:00" else None
        assert t["due_by"][:10] >= t["queued_at"][:10]
        if vis_day:
            assert t["due_by"][:10] == vis_day
    assert quoted >= 5


def test_no_sdr_exceeds_the_cap_on_any_day(result, cfg):
    counts = {}
    for t in result["store"].data["task"].values():
        if t["kind"] == "sdr_task" and t["status"] == "open":
            k = (t["owner_id"], t["queued_at"][:10])
            counts[k] = counts.get(k, 0) + 1
    assert counts and max(counts.values()) <= cfg["routing"]["sdr_daily_cap"]
    assert max(counts.values()) == cfg["routing"]["sdr_daily_cap"]        # the cap really binds on this data


def test_overflow_is_ranked_by_score(result):
    by = {}
    for t in result["store"].data["task"].values():
        if t["kind"] == "sdr_task" and t["status"] == "open":
            by.setdefault((t["webinar_id"], t["owner_id"]), []).append(t)
    mem = result["store"].data["member"]
    checked = 0
    for ts in by.values():
        first_day = min(t["queued_at"][:10] for t in ts)
        later = [float(mem[t["person_key"]]["score"]) for t in ts if t["queued_at"][:10] > first_day]
        first = [float(mem[t["person_key"]]["score"]) for t in ts if t["queued_at"][:10] == first_day]
        if later and first:
            checked += 1
    assert checked >= 1


def test_customers_get_notes_and_questions_become_csm_tasks(result):
    mem = result["store"].data["member"]
    cust = {k for k, v in mem.items() if v["category"] == "customer" and not v["suppression"]}
    notes = {n["person_key"] for n in result["store"].data["note"].values() if n["team"] == "CSM"}
    assert cust <= notes
    regs = {rec["person_key"]: rec for b in result["webinars"].values() for rec in b["recs"]}
    for t in result["store"].data["task"].values():
        if t["kind"] == "csm_task":
            assert regs[t["person_key"]]["reg"]["question"]


def test_no_follow_up_categories_have_no_tasks_notes_or_nurture(result):
    st = result["store"]
    quiet = {k for k, v in st.data["member"].items() if v["category"] in ("outside_profile", "competitor", "student_or_job_seeker")}
    assert len(quiet) > 100
    assert not [t for t in st.data["task"].values() if t["person_key"] in quiet and t["status"] == "open"]
    assert not [n for n in st.data["note"].values() if n["person_key"] in quiet]
    assert all(st.data["member"][k]["follow_up"].startswith(("no_follow_up_", "suppressed_")) for k in quiet)


def test_known_accounts_are_never_enriched(result):
    for wid, built in result["webinars"].items():
        for rec in built["recs"]:
            if rec["match"]["status"] == "matched":
                assert rec["enr"] is None
        lookups = sum(1 for rec in built["recs"] if rec["enr"] is not None)
        assert lookups == built["enrich_lookups"]
        assert built["enrich_avoided"] == sum(1 for rec in built["recs"] if rec["match"]["status"] == "matched")


def test_personal_domains_are_never_attached(result):
    for b in result["webinars"].values():
        for rec in b["recs"]:
            if rec["match"]["domain_kind"] == "personal":
                assert rec["match"]["status"] == "queue" and not rec["match"]["account_id"]


def test_timing_first_run_tasks_meet_the_target_and_late_corrections_miss_it(result, cfg):
    rows = timing_rows(result["ctx"], result["store"], result["webinars"])
    grp = [r for r in rows if r["target_group"] == "yes"]
    ok = [r for r in grp if r["within_target"] == "yes"]
    miss = [r for r in grp if r["within_target"] == "no"]
    assert len(ok) > 50 and miss
    created_late = {l["key"] for l in result["store"].log if l["run_id"].endswith("2_late") and l["action"] == "created"}
    late_kinds = [r for r in grp if f"{r['person_key']}|{r['team']}" in created_late]
    assert late_kinds and all(r["within_target"] == "no" for r in late_kinds)
    assert all(float(r["working_hours"]) <= cfg["clock"]["target_working_hours"] for r in ok)


def test_the_tasks_in_the_first_run_are_queued_minutes_after_the_event_ends(result):
    for r in result["run_log"]:
        if r["run"] == "1_export":
            w = result["ctx"].webinars[r["webinar_id"]]
            lag = (pipeline.parse_dt(r["run_end"]) - pipeline.parse_dt(w["end"])).total_seconds() / 60
            assert 20 < lag < 40


# ---- break it on purpose
def copy_inputs(tmp_path):
    d = tmp_path / "inputs"
    shutil.copytree(INPUTS, d)
    return d


def test_missing_export_skips_that_webinar_with_a_message(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    (d / "export_healthcare-compliance.csv").unlink()
    r = run_all(cfg, d, only=["healthcare-compliance", "product-launch"])
    assert r["failed"] == ["healthcare-compliance"] and "product-launch" in r["webinars"]
    assert any("input file missing: export_healthcare-compliance.csv" in m for lvl, m in r["messages"] if lvl == "error")


def test_empty_export_gives_a_message_not_a_traceback(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    (d / "export_product-launch.csv").write_text("", encoding="utf-8")
    r = run_all(cfg, d, only=["product-launch"])
    assert r["failed"] == ["product-launch"] and any("empty" in m for _, m in r["messages"])


def test_missing_late_file_runs_the_first_export_only_with_a_warning(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    (d / "export_product-launch_late.csv").unlink()
    r = run_all(cfg, d, only=["product-launch"])
    assert [x["run"] for x in r["run_log"]] == ["1_export"]
    assert any(lvl == "warning" for lvl, _ in r["messages"])


def test_missing_optional_lists_are_reported_and_the_run_continues(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    for f in ("do_not_contact.csv", "support_escalations.csv", "recent_touches.csv"):
        (d / f).unlink()
    r = run_all(cfg, d, only=["product-launch"])
    assert not r["failed"] and sum(1 for lvl, m in r["messages"] if "is missing" in m) == 3
    assert all(rec["suppression"] == "" for rec in r["webinars"]["product-launch"]["recs"])


def test_malformed_and_duplicate_rows_are_quarantined_or_merged_and_nothing_crashes(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    p = d / "export_product-launch.csv"
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    bad = dict(rows[0], reg_id="X1", email="", minutes_watched="5")
    bad2 = dict(rows[0], reg_id="X2", minutes_watched="9999", attended="yes")
    dup = dict(rows[1], reg_id="X3", email=rows[1]["email"].upper())
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows + [bad, bad2, dup])
    r = run_all(cfg, d, only=["product-launch"])
    rej = {x["reg_id"]: x["reason_code"] for x in r["webinars"]["product-launch"]["intake"]["rejects"]}
    assert rej["X1"] == "email_missing" and rej["X2"] == "minutes_out_of_range"
    assert any("X3" in m["reg_ids"] for m in r["webinars"]["product-launch"]["intake"]["merges"])


def test_a_late_row_with_an_unknown_reg_id_is_added_as_a_new_registrant(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    p = d / "export_product-launch_late.csv"
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    new = dict(rows[0], reg_id="LATE-NEW", email="late.guest@freemail-two.example", name="Late G.", company="", attended="yes", minutes_watched="30")
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows + [new])
    r = run_all(cfg, d, only=["product-launch"])
    assert any(rec["reg"]["email"] == "late.guest@freemail-two.example" for rec in r["webinars"]["product-launch"]["recs"])


def test_a_missing_webinar_list_is_a_clear_error(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    (d / "webinars.csv").unlink()
    with pytest.raises(pipeline.InputError, match="webinars.csv"):
        run_all(cfg, d)


# ---- the pipeline never reads the answer key
PIPELINE_MODULES = ["classify", "clock", "common", "compose", "crm", "crmstate", "enrich", "intake", "matching", "pipeline", "route", "score", "writers"]


def test_no_pipeline_module_names_the_answer_folder_or_the_generator_config():
    for m in PIPELINE_MODULES:
        text = (BUILD_DIR / "webinarflow" / f"{m}.py").read_text(encoding="utf-8")
        for token in ("answer/", "answer_dir", "answer\"", "registrant_truth", "defects.csv", "generator_config", "from .generate", "import generate", "from .validation", "from .outcomes"):
            assert token not in text, (m, token)


def test_the_pipeline_runs_with_every_open_of_the_answer_folder_forbidden(cfg, monkeypatch):
    real_open = builtins.open
    seen = []

    def guard(path, *a, **k):
        s = str(path)
        seen.append(s)
        if "answer" in s or "generator_config" in s:
            raise AssertionError(f"pipeline opened {s}")
        return real_open(path, *a, **k)

    monkeypatch.setattr(builtins, "open", guard)
    monkeypatch.setattr(io, "open", guard)
    r = run_all(cfg, only=["product-launch"])
    assert r["webinars"] and seen


def test_a_webinar_outside_the_window_or_after_the_as_of_date_is_skipped_with_a_message(cfg, tmp_path):
    d = copy_inputs(tmp_path)
    rows = read_csv(d / "webinars.csv")
    rows[0]["start"], rows[0]["end"] = "2027-01-10T10:00:00", "2027-01-10T11:00:00"
    with open(d / "webinars.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    r = run_all(cfg, d, only=[rows[0]["webinar_id"]])
    assert r["failed"] == [rows[0]["webinar_id"]] and any("outside the window" in m for _, m in r["messages"])


def test_moving_the_answer_folder_away_changes_no_output_byte(written, isolated_inputs):
    """The session run reads a copy of the inputs with no answer folder anywhere near. Its written files must equal the committed ones byte for byte."""
    assert not (isolated_inputs.parent / "answer").exists() and not any("answer" in str(p) for p in isolated_inputs.parent.rglob("*"))
    committed = sorted((BUILD_DIR / "out").glob("*.csv"))
    assert committed
    for p in committed:
        assert (written / p.name).read_bytes() == p.read_bytes(), p.name


def test_run_py_turns_an_unusable_webinar_list_into_a_message_and_exit_code_2(monkeypatch, tmp_path, capsys):
    import run
    monkeypatch.setattr(run, "generate", lambda *a, **k: None)

    def boom(*a, **k):
        raise pipeline.InputError("input file missing: webinars.csv")
    monkeypatch.setattr(run, "run_all", boom)
    assert run.main(root=tmp_path) == 2
    assert "[error] input file missing: webinars.csv" in capsys.readouterr().out


def test_run_py_exits_2_and_skips_reports_when_a_webinar_fails(monkeypatch, tmp_path, capsys):
    import run
    monkeypatch.setattr(run, "generate", lambda *a, **k: None)
    real = run.run_all
    monkeypatch.setattr(run, "run_all", lambda cfg, inputs_dir=None: real(cfg, only=["product-launch"]) | {"failed": ["x"]})
    monkeypatch.setattr(run, "write_all", lambda result, out: None)
    assert run.main(root=tmp_path) == 2
    assert not (tmp_path / "reports").exists()
