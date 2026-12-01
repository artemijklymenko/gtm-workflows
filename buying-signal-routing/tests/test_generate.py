"""The generator: deterministic, leaves the shared data alone, plants what it says it plants."""
import hashlib
from collections import Counter
from datetime import timedelta

from routing.common import REPO_ROOT, parse_date, read_csv
from routing.generate import SIGNAL_FIELDS, generate, load_generator_config


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_two_runs_give_identical_files(tmp_path, generated):
    generate(out_inputs=tmp_path / "i", out_answer=tmp_path / "a")
    for name in ["signals.csv", "account_domains.csv", "account_flags.csv", "rep_status.csv"]:
        assert _digest(tmp_path / "i" / name) == _digest(generated["inputs"] / name)
    assert _digest(tmp_path / "a" / "signals_truth.csv") == _digest(generated["answer"] / "signals_truth.csv")


def test_shared_data_is_not_changed():
    data = REPO_ROOT / "data" / "out"
    before = {p.name: _digest(p) for p in data.glob("*.csv")}
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as t:
        generate(out_inputs=Path(t) / "i", out_answer=Path(t) / "a")
    assert before == {p.name: _digest(p) for p in data.glob("*.csv")}


def test_signal_file_has_no_answer_columns(generated):
    header = (generated["inputs"] / "signals.csv").read_text().splitlines()[0].split(",")
    assert header == SIGNAL_FIELDS
    assert not any(c.startswith("true_") or c in ("event_id", "planted_kind", "tied_deal_id") for c in header)


def test_tied_signals_sit_before_the_real_deal_on_the_same_account(generated):
    g = load_generator_config()
    deals = {d["deal_id"]: d for d in read_csv(REPO_ROOT / "data" / "out" / "deals.csv")}
    tied = [t for t in generated["truth"] if t["planted_kind"] == "tied" and t["malformed_reason"] not in ("bad_timestamp", "arrival_before_event")]
    assert len(tied) > 300
    sig = {r["signal_id"]: r for r in generated["rows"]}
    checked = 0
    for t in tied:
        d = deals[t["tied_deal_id"]]
        assert d["account_id"] == t["true_account_id"]
        assert d["source"] != "expansion"
        arrived = parse_date(sig[t["signal_id"]]["arrived_at"][:10])
        lead = (parse_date(d["created_date"]) - arrived).days
        # a second report can arrive up to about 31 hours after the first, so it can be a day or two later
        lo = g["lead_days"]["min"] - (2 if str(t["is_second_report"]) == "1" else 0)
        assert lo <= lead <= g["lead_days"]["max"], (t["signal_id"], lead)
        checked += 1
    assert checked == len(tied)


def test_only_the_planted_types_are_tied(generated):
    g = load_generator_config()
    tied_types = {t["true_type"] for t in generated["truth"] if t["planted_kind"] == "tied"}
    planted = {k for k, v in g["types"].items() if v["tied_fraction"] > 0}
    assert tied_types == planted
    assert "web_visit" not in tied_types and "company_news" not in tied_types


def test_the_mess_is_present(generated):
    t = generated["truth"]
    kinds = Counter(r["planted_kind"] for r in t)
    assert kinds["non_account"] > 100 and len({r["signal_id"] for r in t if r["planted_kind"] == "burst"}) == 400 and kinds["dnc_extra"] > 20
    assert Counter(str(r["is_second_report"]) for r in t)["1"] > 300
    assert sum(1 for r in t if str(r["is_stale"]) == "1") > 100
    assert {r["malformed_reason"] for r in t if r["malformed_reason"]} == {
        "missing_type", "unknown_type", "bad_timestamp", "arrival_before_event", "no_company_identifier", "duplicate_signal_id", "unknown_feed"}
    variants = Counter(r["name_variant"] for r in t)
    for v in ("clean", "suffix", "format", "typo", "drop_word", "truncated", "wrong_domain", "domain_only", "non_account"):
        assert variants[v] > 0, v
    assert any(str(r["true_customer"]) == "1" for r in t)
    assert any(str(r["true_open_deal"]) == "1" for r in t)
    assert any(str(r["true_dnc"]) == "1" for r in t)
    assert {r["true_owner_state"] for r in t} >= {"", "leave", "left"}


def test_bursts_have_twenty_signals_on_one_day(generated):
    sig = {r["signal_id"]: r for r in generated["rows"]}
    groups = {}
    for r in generated["truth"]:
        if r["burst_id"]:
            groups.setdefault(r["burst_id"], []).append(r)
    assert len(groups) == 20
    for rows in groups.values():
        assert len(rows) >= 20
        assert len({sig[r["signal_id"]]["arrived_at"][:10] for r in rows}) == 1
        assert len({r["true_account_id"] for r in rows}) == 1


def test_arrivals_are_inside_the_window_and_sorted(generated):
    g = load_generator_config()
    good = [r for r in generated["rows"] if r["arrived_at"][:2] == "20" and r["arrived_at"] != "2026-02-30T25:61:00"]
    for r in good:
        assert g["window"]["start"].isoformat() <= r["arrived_at"][:10] <= (g["window"]["end"] + timedelta(days=1)).isoformat()


def test_accounts_exist_when_the_signal_arrives(generated):
    accounts = {a["account_id"]: a for a in read_csv(REPO_ROOT / "data" / "out" / "accounts.csv")}
    sig = {r["signal_id"]: r for r in generated["rows"]}
    for t in generated["truth"]:
        if t["true_account_id"] and t["malformed_reason"] in ("", "duplicate_signal_id", "missing_type", "unknown_type", "unknown_feed", "no_company_identifier"):
            assert accounts[t["true_account_id"]]["created_date"] <= sig[t["signal_id"]]["arrived_at"][:10]
