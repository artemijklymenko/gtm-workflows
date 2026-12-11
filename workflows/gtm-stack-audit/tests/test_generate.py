import csv
import filecmp
import re

from stackaudit import spec
from stackaudit.config import HERE, find_repo_root, load_config, read_csv_rows
from stackaudit.generate import generate


def rows(p):
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_generation_is_byte_identical(tmp_path, cfg):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(cfg, a / "inputs", a / "answer")
    generate(cfg, b / "inputs", b / "answer")
    for d in ("inputs", "answer"):
        for f in sorted((a / d).iterdir()):
            assert filecmp.cmp(f, b / d / f.name, shallow=False), f.name


def test_committed_inputs_match_a_fresh_run(tmp_path, cfg):
    generate(cfg, tmp_path / "inputs", tmp_path / "answer")
    for d in ("inputs", "answer"):
        for f in sorted((tmp_path / d).iterdir()):
            assert (HERE / d / f.name).read_bytes() == f.read_bytes(), f.name


def test_a_different_seed_changes_the_usage(tmp_path, cfg):
    cfg2 = dict(cfg, seed=cfg["seed"] + 1)
    generate(cfg2, tmp_path / "inputs", tmp_path / "answer")
    assert (tmp_path / "inputs" / "usage_monthly.csv").read_bytes() != (HERE / "inputs" / "usage_monthly.csv").read_bytes()


def test_there_are_22_tools_and_25_capabilities():
    assert len(spec.TOOLS) == 22
    assert len(spec.CAPABILITIES) == 25
    assert len(rows(HERE / "inputs" / "tools.csv")) == 22


def test_users_are_the_20_reps_plus_25_generic_plus_leavers_and_accounts():
    users = rows(HERE / "inputs" / "users.csv")
    reps = {r["rep_id"] for r in rows(find_repo_root() / "data" / "out" / "reps.csv")}
    assert reps <= {u["user_id"] for u in users}
    generic = [u for u in users if re.fullmatch(r"[MSCF]\d\d", u["user_id"])]
    assert len(generic) == 25
    assert len([u for u in users if u["status"] == "left"]) == 5
    assert len([u for u in users if u["kind"] == "service"]) == 4


def test_no_real_product_names_in_tool_names():
    names = [t[1] for t in spec.TOOLS]
    for n in names:
        assert re.fullmatch(r"[A-Za-z0-9\- ]+( [AB])?", n)
    assert "CRM" in names


def test_capability_shares_add_to_one():
    by = {}
    for r in rows(HERE / "inputs" / "capabilities.csv"):
        by[r["tool_id"]] = by.get(r["tool_id"], 0) + float(r["usage_share"])
    assert len(by) == 22
    assert all(abs(v - 1) < 0.011 for v in by.values())


def test_contracts_start_plus_term_is_renewal():
    from stackaudit.config import add_months, to_date
    for r in rows(HERE / "inputs" / "contracts.csv"):
        assert add_months(to_date(r["start_date"]), int(r["term_months"])) == to_date(r["renewal_date"])


def test_planted_bad_rows_are_in_the_inputs():
    seats = rows(HERE / "inputs" / "seats.csv")
    assert len([s for s in seats if (s["tool_id"], s["user_id"]) == ("T07", "R05")]) == 2
    assert any(s["user_id"] == "U999" for s in seats)
    assert any(int(u["key_actions"]) < 0 for u in rows(HERE / "inputs" / "usage_monthly.csv"))


def test_answer_key_lists_the_planted_kinds():
    kinds = {r["kind"] for r in rows(HERE / "answer" / "planted.csv")}
    for k in ("seat_never_used", "seat_of_leaver", "overlap_pair", "renewal_missed", "renewal_act_now", "personal_data_no_crm_link",
              "leave_alone", "uplift_clause", "seat_in_grace_not_unused", "integration_seat_idle_not_unused"):
        assert k in kinds, k


def test_no_first_person_or_real_names_in_inputs():
    text = "".join((HERE / "inputs" / f).read_text(encoding="utf-8") for f in ("tools.csv", "users.csv", "tool_requests.csv"))
    assert not re.search(r"\b(I|my|we|our|us)\b", text)
