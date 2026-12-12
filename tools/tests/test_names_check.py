"""The names check finds a listed name from its hash alone, and the allow list is per group and per path."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_repo  # noqa: E402

SALT = "test-salt"
WORD = "zzzvendorco"  # invented, stands in for a real name


def make_repo(tmp_path, text, group="blocked"):
    (tmp_path / "data" / "out").mkdir(parents=True)
    (tmp_path / "data" / "out" / "accounts.csv").write_text("account_id\n", encoding="utf-8")
    (tmp_path / "tools").mkdir()
    hashes = {"salt": SALT, "groups": {group: [check_repo.name_hash(WORD, SALT)]}}
    (tmp_path / "tools" / "names_hashes.json").write_text(json.dumps(hashes), encoding="utf-8")
    (tmp_path / "notes.md").write_text(text, encoding="utf-8")
    return tmp_path


def names_failures(root, allow=None):
    return [f for f in check_repo.run_checks(root, allow or []) if f.startswith("names-")]


def test_a_listed_name_is_found_in_any_case_and_reported_with_its_line(tmp_path):
    root = make_repo(tmp_path, "First line.\nSynced from ZzzVendorCo every night.\n")
    failures = names_failures(root)
    assert len(failures) == 1
    assert failures[0].startswith("names-blocked: notes.md:2:")


def test_a_longer_word_that_contains_the_name_is_not_flagged(tmp_path):
    root = make_repo(tmp_path, "The zzzvendorcology of things.\n")
    assert names_failures(root) == []


def test_the_allow_list_is_per_group(tmp_path):
    root = make_repo(tmp_path, "Uses zzzvendorco.\n", group="model")
    assert names_failures(root, [("names-blocked", "notes.md")]) != []
    assert names_failures(root, [("names-model", "notes.md")]) == []


def test_the_hash_file_itself_holds_no_clear_names():
    data = json.loads((Path(__file__).resolve().parents[1] / "names_hashes.json").read_text(encoding="utf-8"))
    for hashes in data["groups"].values():
        assert all(len(h) == 16 and all(c in "0123456789abcdef" for c in h) for h in hashes)


def test_no_hash_file_means_no_names_check(tmp_path):
    root = make_repo(tmp_path, "Uses zzzvendorco.\n")
    (root / "tools" / "names_hashes.json").unlink()
    assert names_failures(root) == []
