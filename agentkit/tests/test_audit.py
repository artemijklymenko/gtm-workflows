import json

import pytest
from conftest import sub

from agentkit.audit import GENESIS, AuditLog, entry_hash, read_entries, verify
from agentkit.clock import FixedClock
from agentkit.paths import repo_root


def new_log(folder):
    clock = FixedClock("2026-11-30")
    lg = AuditLog(folder / "audit.jsonl", clock)
    for i in range(5):
        lg.append("agent", "event_%d" % i, "S-1", {"n": i})
        clock.advance(minutes=1)
    return lg


@pytest.fixture
def log(tmp_path):
    return new_log(tmp_path)


def lines(lg):
    return lg.path.read_text().splitlines()


def write(lg, ls):
    lg.path.write_text("\n".join(ls) + "\n")


def check_entries_chain_from_genesis(log):
    es = log.entries()
    assert es[0]["prev"] == GENESIS and all(es[i]["prev"] == es[i - 1]["hash"] for i in range(1, 5))
    assert [e["seq"] for e in es] == [1, 2, 3, 4, 5]


def check_entry_fields_and_clock_time(log):
    e = log.entries()[0]
    assert e["ts"] == "2026-11-30T09:00:00" and e["actor"] == "agent" and e["subject"] == "S-1" and e["details"] == {"n": 0}
    assert log.entries()[1]["ts"] == "2026-11-30T09:01:00"


def check_verify_ok_on_untouched_log(log):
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


def check_verify_detects_deleted_first_line(log):
    write(log, lines(log)[1:])
    assert verify(log.path).line == 1


def test_verify_detects_reorder(log):
    ls = lines(log)
    ls[1], ls[2] = ls[2], ls[1]
    write(log, ls)
    v = verify(log.path)
    assert not v.ok and v.line == 2


def check_verify_detects_inserted_line(log):
    ls = lines(log)
    ls.insert(2, ls[0])
    write(log, ls)
    assert not verify(log.path).ok


def check_verify_detects_edit_with_recomputed_hash_of_that_line_only(log):
    ls = lines(log)
    e = json.loads(ls[1])
    e["event"] = "forged"
    e["hash"] = entry_hash(e)
    ls[1] = json.dumps(e, sort_keys=True)
    write(log, ls)
    v = verify(log.path)
    assert not v.ok and v.line == 3                         # the next line no longer links to it


def check_verify_malformed_and_blank_lines(log):
    ls = lines(log)
    ls[3] = "not json"
    write(log, ls)
    assert verify(log.path).line == 4
    ls[3] = ""
    write(log, ls)
    assert "blank" in verify(log.path).reason


def check_verify_missing_file_and_empty_file(tmp_path):
    assert not verify(tmp_path / "none.jsonl").ok
    p = tmp_path / "e.jsonl"
    p.write_text("")
    assert verify(p).ok and verify(p).entries == 0


def check_verify_entry_missing_fields(log):
    write(log, ['{"seq": 1}'])
    assert not verify(log.path).ok


def check_truncated_tail_caught_only_with_expected_head(log):
    head = log.head()
    write(log, lines(log)[:-1])
    assert verify(log.path).ok
    v = verify(log.path, expected_head=head)
    assert not v.ok and "end" in v.reason


def check_expected_head_matches_when_intact(log):
    assert log.verify(expected_head=log.head()).ok


def check_append_continues_chain_across_instances(log):
    other = AuditLog(log.path, FixedClock("2026-12-01"))
    other.append("b", "x", "S-2")
    assert verify(log.path).ok and verify(log.path).entries == 6


def check_append_refuses_to_extend_a_corrupt_tail(log):
    with open(log.path, "a") as f:
        f.write("garbage\n")
    with pytest.raises(ValueError, match="verify"):
        log.append("a", "e", "s")


def check_details_are_scrubbed_of_key_shaped_text(tmp_path):
    lg = AuditLog(tmp_path / "a.jsonl", FixedClock("2026-11-30"))
    lg.append("a", "e", "s", {"msg": "error with sk-ant-abcdefgh12345678", "nested": ["sk-ant-abcdefgh12345678"]})
    assert "sk-ant" not in lg.path.read_text()
    assert verify(lg.path).ok


def check_read_entries_skips_unreadable_lines(log):
    with open(log.path, "a") as f:
        f.write("junk\n")
    assert len(read_entries(log.path)) == 5


def check_log_is_deterministic(tmp_path):
    def build(name):
        lg = AuditLog(tmp_path / name, FixedClock("2026-11-30"))
        lg.append("a", "e", "s", {"k": [1, 2]})
        lg.append("a", "f", "s")
        return lg.path.read_bytes()
    assert build("1.jsonl") == build("2.jsonl")


def check_creates_parent_folder(tmp_path):
    lg = AuditLog(tmp_path / "x" / "y" / "a.jsonl", FixedClock("2026-11-30"))
    lg.append("a", "e", "s")
    assert lg.path.is_file()


# ---- clock and paths ----------------------------------------------------------------------------------------------

def check_clock_advance_and_no_backward():
    c = FixedClock("2026-11-30")
    assert c.iso() == "2026-11-30T09:00:00"
    c.advance(minutes=90)
    assert c.iso() == "2026-11-30T10:30:00"
    c.advance(days=7)
    assert c.iso() == "2026-12-07T10:30:00"
    with pytest.raises(ValueError):
        c.advance(minutes=-1)


def check_clock_accepts_datetime_and_full_string():
    from datetime import date, datetime
    assert FixedClock(datetime(2026, 1, 2, 3, 4)).iso() == "2026-01-02T03:04:00"
    assert FixedClock(date(2026, 1, 2)).iso() == "2026-01-02T09:00:00"
    assert FixedClock("2026-01-02T05:06:07").iso() == "2026-01-02T05:06:07"


def check_repo_root_walks_up(tmp_path):
    (tmp_path / "data" / "out").mkdir(parents=True)
    (tmp_path / "data" / "out" / "accounts.csv").write_text("id\n")
    deep = tmp_path / "agents" / "x" / "y"
    deep.mkdir(parents=True)
    f = deep / "m.py"
    f.write_text("")
    assert repo_root(f) == tmp_path and repo_root(deep) == tmp_path


def check_repo_root_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        repo_root(tmp_path)


def test_repo_root_default_finds_this_repo():
    assert (repo_root() / "data" / "out" / "accounts.csv").is_file()


def test_audit_chain_is_written_and_verifies(tmp_path):
    """Audit chain is written and verifies."""
    for check in (
            check_entries_chain_from_genesis,
            check_entry_fields_and_clock_time,
            check_verify_ok_on_untouched_log,
            check_append_continues_chain_across_instances,
            check_expected_head_matches_when_intact,
    ):
        check(new_log(sub(tmp_path, check)))


def test_audit_inserted_and_deleted_first_line_are_found(tmp_path):
    """Audit inserted and deleted first line are found."""
    for check in (
            check_verify_detects_deleted_first_line,
            check_verify_detects_inserted_line,
    ):
        check(new_log(sub(tmp_path, check)))


def test_audit_forged_and_malformed_lines_are_found(tmp_path):
    """Audit forged and malformed lines are found."""
    for check in (
            check_verify_detects_edit_with_recomputed_hash_of_that_line_only,
            check_verify_malformed_and_blank_lines,
            check_verify_entry_missing_fields,
    ):
        check(new_log(sub(tmp_path, check)))


def test_audit_tail_and_corrupt_end(tmp_path):
    """Audit tail and corrupt end."""
    for check in (
            check_truncated_tail_caught_only_with_expected_head,
            check_append_refuses_to_extend_a_corrupt_tail,
            check_read_entries_skips_unreadable_lines,
    ):
        check(new_log(sub(tmp_path, check)))


def test_audit_files_scrubbing_and_determinism(tmp_path):
    """Audit files scrubbing and determinism."""
    for check in (
            check_verify_missing_file_and_empty_file,
            check_details_are_scrubbed_of_key_shaped_text,
            check_log_is_deterministic,
            check_creates_parent_folder,
    ):
        check(sub(tmp_path, check))


def test_clock_moves_only_forward(tmp_path):
    """Clock moves only forward."""
    for check in (
            check_clock_advance_and_no_backward,
            check_clock_accepts_datetime_and_full_string,
    ):
        check()


def test_repo_root_walks_up_and_fails_cleanly(tmp_path):
    """Repo root walks up and fails cleanly."""
    for check in (
            check_repo_root_walks_up,
            check_repo_root_missing_raises,
    ):
        check(sub(tmp_path, check))


# ---- review fixes: what verify catches, with and without an expected head --------------------------------------------

def rebuilt(entries):
    """Entries with the chain recomputed, as someone who knows the hash rule could write them."""
    prev, out = GENESIS, []
    for e in entries:
        e = {k: e[k] for k in ("seq", "ts", "actor", "event", "subject", "details")} | {"prev": prev}
        e["hash"] = entry_hash(e)
        prev = e["hash"]
        out.append(json.dumps(e, sort_keys=True))
    return out


def test_a_field_added_to_a_line_is_found(log):
    ls = lines(log)
    e = json.loads(ls[1])
    e["approved"] = True
    write(log, [ls[0], json.dumps(e)] + ls[2:])
    v = verify(log.path)
    assert not v.ok and v.line == 2 and "field outside the hash" in v.reason


def test_sequence_check_catches_a_rebuilt_chain_with_a_gap(log):
    es = log.entries()
    es[2]["seq"] = 9
    write(log, rebuilt(es))
    v = verify(log.path)
    assert not v.ok and v.line == 3 and "sequence" in v.reason


def test_cut_tail_is_found_only_with_the_expected_head(log):
    head = log.head()
    write(log, lines(log)[:-2])
    assert verify(log.path).ok                              # the chain alone cannot see a cut tail
    v = verify(log.path, expected_head=head)
    assert not v.ok and "cut at the end" in v.reason
    log.path.write_text("")
    assert verify(log.path).ok and not verify(log.path, expected_head=head).ok


def test_a_line_appended_by_hand_is_found_unless_its_hash_is_right(log):
    head = log.head()
    last = log.entries()[-1]
    forged = {"seq": 6, "ts": last["ts"], "actor": "x", "event": "approved", "subject": "P-0001", "details": {}, "prev": last["hash"]}
    write(log, lines(log) + [json.dumps(dict(forged, hash="f" * 64))])
    assert not verify(log.path).ok and "hash does not match" in verify(log.path).reason
    write(log, lines(log)[:-1] + [json.dumps(dict(forged, hash=entry_hash(forged)))])
    assert verify(log.path).ok                              # a correct hash needs no key: only the stored head catches it
    assert not verify(log.path, expected_head=head).ok


def _append_many(args):
    folder, worker = args
    lg = AuditLog(folder / "audit.jsonl", FixedClock("2026-11-30"))
    for k in range(25):
        lg.append(f"w{worker}", "event", f"S-{worker}-{k}", {"k": k})


def test_four_processes_appending_at_once_keep_one_unbroken_chain(tmp_path):
    import multiprocessing
    try:
        ctx = multiprocessing.get_context("fork")
    except ValueError:
        pytest.skip("needs fork")
    with ctx.Pool(4) as pool:
        pool.map(_append_many, [(tmp_path, w) for w in range(4)])
    v = verify(tmp_path / "audit.jsonl")
    assert v.ok and v.entries == 100
