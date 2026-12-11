import pytest

from salesplan import config, dataio
from salesplan.config import PlanError
from helpers import copy_data, edit


def load(path, cfg):
    return dataio.load(path, cfg)


def test_clean_data_has_no_quarantine(cfg):
    d = dataio.load(__import__("helpers").DATA, cfg)
    assert d["quarantine"] == []
    assert len(d["deals"]) == 958
    assert len(d["accounts"]) == 600
    assert len(d["aes"]) == 8


def test_missing_file(tmp_path, cfg):
    p = copy_data(tmp_path / "d")
    import os
    os.remove(os.path.join(p, "deals.csv"))
    with pytest.raises(PlanError, match="deals.csv"):
        load(p, cfg)


def test_empty_file(tmp_path, cfg):
    p = copy_data(tmp_path / "d")
    open(p + "/accounts.csv", "w").close()
    with pytest.raises(PlanError, match="empty"):
        load(p, cfg)


def test_header_only_file(tmp_path, cfg):
    p = copy_data(tmp_path / "d")
    edit(p, "deals.csv", lambda rows: [])
    with pytest.raises(PlanError, match="no rows"):
        load(p, cfg)


def test_missing_column(tmp_path, cfg):
    p = copy_data(tmp_path / "d")
    txt = open(p + "/reps.csv").read().replace("annual_quota_eur", "quota")
    open(p + "/reps.csv", "w").write(txt)
    with pytest.raises(PlanError, match="annual_quota_eur"):
        load(p, cfg)


def _quarantined(tmp_path, cfg, fn, file="deals.csv"):
    p = copy_data(tmp_path / "d")
    edit(p, file, fn)
    return load(p, cfg)["quarantine"]


def test_non_numeric_amount_quarantined(tmp_path, cfg):
    def f(rows):
        rows[5]["amount_eur"] = "abc"
    q = _quarantined(tmp_path, cfg, f)
    assert len(q) == 1 and q[0]["file"] == "deals.csv" and q[0]["row"] == 7


def test_negative_amount_quarantined(tmp_path, cfg):
    def f(rows):
        rows[3]["amount_eur"] = "-5"
    q = _quarantined(tmp_path, cfg, f)
    assert "above 0" in q[0]["reason"]


def test_duplicate_deal_quarantined_first_kept(tmp_path, cfg):
    def f(rows):
        rows.append(dict(rows[0]))
    p = copy_data(tmp_path / "d")
    edit(p, "deals.csv", f)
    d = dataio.load(p, cfg)
    assert len(d["deals"]) == 958
    assert d["quarantine"][0]["reason"] == "duplicate deal_id"


def test_close_before_created(tmp_path, cfg):
    def f(rows):
        r = next(x for x in rows if x["outcome"] == "won")
        r["close_date"] = "2000-01-01"
    q = _quarantined(tmp_path, cfg, f)
    assert "before creation" in q[0]["reason"]


def test_close_after_as_of_is_late_data(tmp_path, cfg):
    def f(rows):
        r = next(x for x in rows if x["outcome"] == "won")
        r["close_date"] = "2027-02-01"
    q = _quarantined(tmp_path, cfg, f)
    assert "after the as-of date" in q[0]["reason"]


def test_bad_date(tmp_path, cfg):
    def f(rows):
        rows[0]["created_date"] = "31/12/2025"
    assert _quarantined(tmp_path, cfg, f)


def test_unknown_segment_and_outcome(tmp_path, cfg):
    def f(rows):
        rows[0]["segment_id"] = "XX"
        rows[1]["outcome"] = "maybe"
    q = _quarantined(tmp_path, cfg, f)
    assert len(q) == 2


def test_closed_deal_without_close_date(tmp_path, cfg):
    def f(rows):
        r = next(x for x in rows if x["outcome"] == "lost")
        r["close_date"] = ""
    assert "without a close date" in _quarantined(tmp_path, cfg, f)[0]["reason"]


def test_account_with_unknown_owner(tmp_path, cfg):
    def f(rows):
        rows[0]["owner_ae_id"] = "R99"
    q = _quarantined(tmp_path, cfg, f, "accounts.csv")
    assert "not a known AE" in q[0]["reason"]


def test_deal_on_quarantined_account_is_quarantined(tmp_path, cfg):
    p = copy_data(tmp_path / "d")
    edit(p, "accounts.csv", lambda rows: rows.__setitem__(0, dict(rows[0], owner_ae_id="R99")))
    d = dataio.load(p, cfg)
    assert any(q["file"] == "deals.csv" and "not in accounts.csv" in q["reason"] for q in d["quarantine"])


def test_unknown_customer_status(tmp_path, cfg):
    q = _quarantined(tmp_path, cfg, lambda rows: rows[0].update(status="zombie"), "customers.csv")
    assert "unknown status" in q[0]["reason"]


def test_no_aes_is_fatal(tmp_path, cfg):
    p = copy_data(tmp_path / "d")
    edit(p, "reps.csv", lambda rows: [r for r in rows if r["role"] != "Account Executive"])
    with pytest.raises(PlanError, match="Account Executive"):
        load(p, cfg)


def test_run_prints_message_not_traceback(tmp_path, capsys):
    import run
    p = copy_data(tmp_path / "d")
    import os
    os.remove(p + "/deals.csv")
    code = run.main(data_dir=p, write=False)
    out = capsys.readouterr().out
    assert code == 2 and "Plan not built" in out and "Traceback" not in out
