import json

import pytest
from agentkit.audit import GENESIS, AuditLog, entry_hash, read_entries, verify
from agentkit.clock import FixedClock
from agentkit.paths import repo_root


@pytest.fixture
def log(tmp_path):
    clock = FixedClock("2026-11-30")
    lg = AuditLog(tmp_path / "audit.jsonl", clock)
    for i in range(5):
        lg.append("agent", "event_%d" % i, "S-1", {"n": i})
        clock.advance(minutes=1)
    return lg


def lines(lg):
    return lg.path.read_text().splitlines()


def write(lg, ls):
    lg.path.write_text("\n".join(ls) + "\n")


def test_entries_chain_from_genesis(log):
    es = log.entries()
    assert es[0]["prev"] == GENESIS and all(es[i]["prev"] == es[i - 1]["hash"] for i in range(1, 5))
    assert [e["seq"] for e in es] == [1, 2, 3, 4, 5]


def test_entry_fields_and_clock_time(log):
    e = log.entries()[0]
    assert e["ts"] == "2026-11-30T09:00:00" and e["actor"] == "agent" and e["subject"] == "S-1" and e["details"] == {"n": 0}
    assert log.entries()[1]["ts"] == "2026-11-30T09:01:00"


def test_verify_ok_on_untouched_log(log):
    v = log.verify()
    assert v.ok and v.entries == 5 and v.line is None and bool(v)


def test_verify_detects_edit(log):
    ls = lines(log)
    e = json.loads(ls[2])
    e["details"] = {"n": 99}
    ls[2] = json.dumps(e, sort_keys=True)
    write(log, ls)
    v = verify(log.path)
    assert not v.ok and v.line == 3 and "edited" in v.reason


def test_verify_detects_deleted_middle_line(log):
    ls = lines(log)
    del ls[1]
    write(log, ls)
    v = verify(log.path)
    assert not v.ok and v.line == 2 and "deleted" in v.reason


def test_verify_detects_deleted_first_line(log):
    write(log, lines(log)[1:])
    assert verify(log.path).line == 1


def test_verify_detects_reorder(log):
    ls = lines(log)
    ls[1], ls[2] = ls[2], ls[1]
    write(log, ls)
    v = verify(log.path)
    assert not v.ok and v.line == 2


def test_verify_detects_inserted_line(log):
    ls = lines(log)
    ls.insert(2, ls[0])
    write(log, ls)
    assert not verify(log.path).ok


def test_verify_detects_edit_with_recomputed_hash_of_that_line_only(log):
    ls = lines(log)
    e = json.loads(ls[1])
    e["event"] = "forged"
    e["hash"] = entry_hash(e)
    ls[1] = json.dumps(e, sort_keys=True)
    write(log, ls)
    v = verify(log.path)
    assert not v.ok and v.line == 3                         # the next line no longer links to it


def test_verify_malformed_and_blank_lines(log):
    ls = lines(log)
    ls[3] = "not json"
    write(log, ls)
    assert verify(log.path).line == 4
    ls[3] = ""
    write(log, ls)
    assert "blank" in verify(log.path).reason


def test_verify_missing_file_and_empty_file(tmp_path):
    assert not verify(tmp_path / "none.jsonl").ok
    p = tmp_path / "e.jsonl"
    p.write_text("")
    assert verify(p).ok and verify(p).entries == 0


def test_verify_entry_missing_fields(log):
    write(log, ['{"seq": 1}'])
    assert not verify(log.path).ok


def test_truncated_tail_caught_only_with_expected_head(log):
    head = log.head()
    write(log, lines(log)[:-1])
    assert verify(log.path).ok
    v = verify(log.path, expected_head=head)
    assert not v.ok and "end" in v.reason


def test_expected_head_matches_when_intact(log):
    assert log.verify(expected_head=log.head()).ok


def test_append_continues_chain_across_instances(log):
    other = AuditLog(log.path, FixedClock("2026-12-01"))
    other.append("b", "x", "S-2")
    assert verify(log.path).ok and verify(log.path).entries == 6


def test_append_refuses_to_extend_a_corrupt_tail(log):
    with open(log.path, "a") as f:
        f.write("garbage\n")
    with pytest.raises(ValueError, match="verify"):
        log.append("a", "e", "s")


def test_details_are_scrubbed_of_key_shaped_text(tmp_path):
    lg = AuditLog(tmp_path / "a.jsonl", FixedClock("2026-11-30"))
    lg.append("a", "e", "s", {"msg": "error with sk-ant-abcdefgh12345678", "nested": ["sk-ant-abcdefgh12345678"]})
    assert "sk-ant" not in lg.path.read_text()
    assert verify(lg.path).ok


def test_read_entries_skips_unreadable_lines(log):
    with open(log.path, "a") as f:
        f.write("junk\n")
    assert len(read_entries(log.path)) == 5


def test_log_is_deterministic(tmp_path):
    def build(name):
        lg = AuditLog(tmp_path / name, FixedClock("2026-11-30"))
        lg.append("a", "e", "s", {"k": [1, 2]})
        lg.append("a", "f", "s")
        return lg.path.read_bytes()
    assert build("1.jsonl") == build("2.jsonl")


def test_creates_parent_folder(tmp_path):
    lg = AuditLog(tmp_path / "x" / "y" / "a.jsonl", FixedClock("2026-11-30"))
    lg.append("a", "e", "s")
    assert lg.path.is_file()


# ---- clock and paths ----------------------------------------------------------------------------------------------

def test_clock_advance_and_no_backward():
    c = FixedClock("2026-11-30")
    assert c.iso() == "2026-11-30T09:00:00"
    c.advance(minutes=90)
    assert c.iso() == "2026-11-30T10:30:00"
    c.advance(days=7)
    assert c.iso() == "2026-12-07T10:30:00"
    with pytest.raises(ValueError):
        c.advance(minutes=-1)


def test_clock_accepts_datetime_and_full_string():
    from datetime import date, datetime
    assert FixedClock(datetime(2026, 1, 2, 3, 4)).iso() == "2026-01-02T03:04:00"
    assert FixedClock(date(2026, 1, 2)).iso() == "2026-01-02T09:00:00"
    assert FixedClock("2026-01-02T05:06:07").iso() == "2026-01-02T05:06:07"


def test_repo_root_walks_up(tmp_path):
    (tmp_path / "data" / "out").mkdir(parents=True)
    (tmp_path / "data" / "out" / "accounts.csv").write_text("id\n")
    deep = tmp_path / "agents" / "x" / "y"
    deep.mkdir(parents=True)
    f = deep / "m.py"
    f.write_text("")
    assert repo_root(f) == tmp_path and repo_root(deep) == tmp_path


def test_repo_root_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        repo_root(tmp_path)


def test_repo_root_default_finds_this_repo():
    assert (repo_root() / "data" / "out" / "accounts.csv").is_file()
