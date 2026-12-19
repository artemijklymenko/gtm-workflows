"""The names check reads a private word list from outside the repo, and is skipped when there is none."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_repo  # noqa: E402

WORD = "zzzvendorco"  # invented, stands in for a real name


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A small repo in one folder and the word list in another, with the environment variable pointing at the list."""
    root = tmp_path / "repo"
    (root / "data" / "out").mkdir(parents=True)
    (root / "data" / "out" / "accounts.csv").write_text("account_id\n", encoding="utf-8")
    (root / "tools").mkdir()
    private = tmp_path / "private"
    private.mkdir()
    monkeypatch.setenv(check_repo.NAMES_ENV, str(private / "names.txt"))
    return root


def write(repo, text, words=f"[blocked]\n{WORD}\n"):
    (repo / "notes.md").write_text(text, encoding="utf-8")
    (repo.parent / "private" / "names.txt").write_text(words, encoding="utf-8")


def names_failures(root, allow=None):
    return [f for f in check_repo.run_checks(root, allow or []) if f.startswith("names-")]


def test_a_listed_name_is_found_in_any_case_and_reported_with_its_line(repo):
    write(repo, "First line.\nSynced from ZzzVendorCo every night.\n")
    failures = names_failures(repo)
    assert len(failures) == 1
    assert failures[0].startswith("names-blocked: notes.md:2:")


def test_a_longer_word_that_contains_the_name_is_not_flagged(repo):
    write(repo, "The zzzvendorcology of things.\n")
    assert names_failures(repo) == []


def test_the_allow_list_is_per_group(repo):
    write(repo, "Uses zzzvendorco.\n", words=f"[model]\n{WORD}\n")
    assert names_failures(repo, [("names-blocked", "notes.md")]) != []
    assert names_failures(repo, [("names-model", "notes.md")]) == []


def test_the_list_can_hold_several_groups_comments_and_blank_lines(repo):
    words = f"# private list\n\n[blocked]\n{WORD}  # a vendor\n\n[integration]\nqqqcrmco\n[social]\nwwwnetco\n"
    write(repo, "Uses zzzvendorco.\nSynced to QqqCrmCo.\nProfile on wwwnetco.\n", words=words)
    assert [f.split(":")[0] for f in names_failures(repo)] == ["names-blocked", "names-integration", "names-social"]


def test_a_word_before_any_group_line_counts_as_blocked(repo):
    write(repo, "Uses zzzvendorco.\n", words=f"{WORD}\n")
    assert names_failures(repo)[0].startswith("names-blocked: notes.md:1:")


@pytest.mark.parametrize("setup", ["unset", "empty", "missing file"])
def test_without_a_list_the_names_check_is_skipped_with_one_line_and_the_rest_still_runs(repo, monkeypatch, capsys, setup):
    write(repo, "Uses zzzvendorco.\nIt costs \u2014 a lot.\n")
    if setup == "unset":
        monkeypatch.delenv(check_repo.NAMES_ENV)
    elif setup == "empty":
        monkeypatch.setenv(check_repo.NAMES_ENV, "  ")
    else:
        (repo.parent / "private" / "names.txt").unlink()
    failures = check_repo.run_checks(repo, [])
    printed = [line for line in capsys.readouterr().out.splitlines() if line.startswith("names:")]
    assert len(printed) == 1 and "skipped" in printed[0] and check_repo.NAMES_ENV in printed[0]
    assert not any(f.startswith("names-") for f in failures)
    assert any(f.startswith("dashes: notes.md:2:") for f in failures), failures


def test_the_skip_line_does_not_print_the_path(repo, capsys):
    write(repo, "Nothing here.\n")
    (repo.parent / "private" / "names.txt").unlink()
    check_repo.run_checks(repo, [])
    assert "private" not in capsys.readouterr().out


def test_a_list_kept_inside_the_repo_is_refused(repo, monkeypatch):
    write(repo, "Uses zzzvendorco.\n")
    inside = repo / "tools" / "names.txt"
    inside.write_text(f"[blocked]\n{WORD}\n", encoding="utf-8")
    monkeypatch.setenv(check_repo.NAMES_ENV, str(inside))
    failures = names_failures(repo)
    assert len(failures) == 1 and failures[0].startswith("names-list:") and "outside" in failures[0]


def test_the_repo_holds_no_names_file():
    tools = Path(__file__).resolve().parents[1]
    assert not list(tools.glob("names*")) and not list(tools.parent.glob("names*"))
