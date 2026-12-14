import subprocess

import pytest
from conftest import make_build

import check_repo


def run(repo, allow=None):
    return check_repo.run_checks(repo, allow if allow is not None else [])


def write(repo, name, text, binary=False):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if binary:
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8", newline="")
    return path


def kinds(failures):
    return sorted({f.split(":", 1)[0] for f in failures})


def test_a_clean_repo_passes(repo):
    make_build(repo)
    assert run(repo) == []


# links
def test_a_broken_link_is_reported_with_its_line(repo):
    write(repo, "docs/A.md", "# A\n\nSee [b](B.md).\n")
    (failure,) = run(repo)
    assert failure.startswith("links: docs/A.md:3:") and "B.md" in failure


def test_a_working_link_a_folder_link_and_an_anchor_pass(repo):
    write(repo, "docs/A.md", "[b](B.md#part) [up](../README.md) [dir](../docs/) [self](#top)\n")
    write(repo, "docs/B.md", "# B\n")
    assert run(repo) == []


def test_images_are_checked_too(repo):
    write(repo, "docs/A.md", "![chart](charts/x.png)\n")
    assert kinds(run(repo)) == ["links"]
    write(repo, "docs/charts/x.png", b"\x89PNG", binary=True)
    assert run(repo) == []


def test_external_links_are_not_fetched_or_judged(repo):
    write(repo, "docs/A.md", "[x](https://example.invalid/a) [m](mailto:a@b.c)\n")
    assert run(repo) == []


def test_links_in_code_are_ignored(repo):
    write(repo, "docs/A.md", "Use `[a](missing.md)` here.\n\n```\n[b](missing.md)\n```\n")
    assert run(repo) == []


def test_a_link_that_leaves_the_repo_is_reported(repo):
    write(repo, "README2.md", "[x](../../outside.md)\n")
    assert any("leaves the repository" in f for f in run(repo))


def test_reference_style_links_are_checked(repo):
    write(repo, "docs/A.md", "[x][r]\n\n[r]: missing.md\n")
    assert kinds(run(repo)) == ["links"]


# prose
@pytest.mark.parametrize("sentence", ["I wrote this.", "We tested it.", "This is our rule.", "It helps us.", "Send me a note.", "That is my view.", "I'm sure."])
def test_first_person_is_reported(repo, sentence):
    write(repo, "docs/A.md", f"# A\n\n{sentence}\n")
    assert kinds(run(repo)) == ["first-person"]


@pytest.mark.parametrize("sentence", ["The US market.", "Use the Roman numeral I in code.".replace(" I ", " one "), "A bonus (usual) case.", "Weekly review.", "Use `I` in code.", "The me-too feature.", "Menu items."])
def test_other_words_are_not_flagged(repo, sentence):
    write(repo, "docs/A.md", f"# A\n\n{sentence}\n")
    assert run(repo) == []


def test_first_person_inside_a_code_block_is_allowed(repo):
    write(repo, "docs/A.md", "```\nI am a log line\n```\n")
    assert run(repo) == []


def test_em_and_en_dashes_are_reported(repo):
    write(repo, "docs/A.md", "One — two.\n\nThree – four.\n")
    failures = run(repo)
    assert kinds(failures) == ["dashes"] and len(failures) == 2


def test_dashes_in_python_files_are_not_a_markdown_problem(repo):
    write(repo, "tools/x.py", "# a — b\n")
    assert run(repo) == []


# secrets
@pytest.mark.parametrize(
    "line",
    ["key = 'sk-ant-api03-abcdefghijklmnopqrstuvwx'", "token: pat-" + "na1-12345678-aaaa-bbbb-cccc-dddddddddddd", "t = 'ghp_abcdefghijklmnopqrstuvwxyz0123456789'", "AKIAABCDEFGHIJKLMNOP", "secret = '" + "a1" * 20 + "'"],
)
def test_key_shaped_strings_are_reported(repo, line):
    write(repo, "tools/conf.py", line + "\n")
    assert kinds(run(repo)) == ["secrets"]


def test_a_labelled_content_hash_is_not_a_secret(repo):
    write(repo, "data/x.json", '{"content_sha256": "' + "ab" * 32 + '"}\n')
    assert run(repo) == []


def test_short_words_with_sk_are_fine(repo):
    write(repo, "docs/A.md", "The sk-learn style task-force is a risk-free test.\n")
    assert run(repo) == []


# structure
@pytest.mark.parametrize("missing", ["README.md", "DESIGN.md", "notes/CHANGELOG.md", "tests/test_x.py", "run.py"])
def test_a_build_with_a_missing_part_is_reported(repo, missing):
    folder = make_build(repo)
    (folder / missing).unlink()
    assert "structure" in kinds(run(repo))


def test_a_folder_without_build_yaml_is_reported(repo):
    (repo / "workflows" / "stray").mkdir(parents=True)
    (repo / "workflows" / "stray" / "run.py").write_text("x = 1\n", encoding="utf-8")
    assert any("workflows/stray/build.yaml" in f for f in run(repo))


def test_an_invalid_build_yaml_is_reported_as_structure(repo):
    make_build(repo, theme="Nope")
    assert any(f.startswith("structure:") and "theme" in f for f in run(repo))


def test_the_headline_number_must_appear_in_the_build(repo):
    make_build(repo, headline_result="It found 999 things.")
    assert kinds(run(repo)) == ["headline"]


def test_the_headline_number_is_found_with_a_thousands_separator(repo):
    folder = make_build(repo, headline_result="It found 12,345 things.")
    (folder / "README.md").write_text("12345 rows\n", encoding="utf-8")
    assert run(repo) == []


def test_a_number_in_a_test_file_does_not_count(repo):
    folder = make_build(repo, headline_result="It found 777 things.")
    (folder / "tests" / "test_x.py").write_text("x = 777\n", encoding="utf-8")
    assert kinds(run(repo)) == ["headline"]


# files
def test_a_file_over_two_megabytes_is_reported(repo):
    write(repo, "data/big.bin", b"0" * (2 * 1024 * 1024 + 1), binary=True)
    assert kinds(run(repo)) == ["size"]


def test_a_file_of_exactly_two_megabytes_is_fine(repo):
    write(repo, "data/ok.bin", b"0" * (2 * 1024 * 1024), binary=True)
    assert run(repo) == []


@pytest.mark.parametrize("name", ["workflows/x/__pycache__/m.pyc", ".DS_Store", "docs/.DS_Store", "n/.ipynb_checkpoints/a.ipynb", "x/m.pyc"])
def test_junk_files_are_reported(repo, name):
    write(repo, name, b"x", binary=True)
    assert "junk" in kinds(run(repo))


def test_crlf_line_endings_are_reported(repo):
    write(repo, "docs/A.md", "line one\r\nline two\r\n")
    assert kinds(run(repo)) == ["eol"]


def test_binary_files_are_not_checked_for_line_endings(repo):
    write(repo, "docs/pic.png", b"\x89PNG\r\n\x1a\n", binary=True)
    assert run(repo) == []


# allowlist
def test_the_allowlist_silences_only_the_named_check_and_path(repo):
    write(repo, "docs/A.md", "I wrote this — here.\n")
    write(repo, "docs/B.md", "I wrote this.\n")
    failures = run(repo, [("first-person", "docs/A.md")])
    assert sorted(kinds(failures)) == ["dashes", "first-person"]
    assert not any("A.md" in f and f.startswith("first-person") for f in failures)
    assert any("B.md" in f and f.startswith("first-person") for f in failures)


def test_allowlist_file_parsing(tmp_path):
    path = tmp_path / "allow.txt"
    path.write_text("# comment\n\nsize data/big.bin   # why\nlinks docs/*.md\n", encoding="utf-8")
    assert check_repo.load_allowlist(path) == [("size", "data/big.bin"), ("links", "docs/*.md")]
    assert check_repo.load_allowlist(tmp_path / "missing.txt") == []


def test_the_allowlist_file_is_read_from_tools(repo):
    write(repo, "docs/A.md", "I wrote this.\n")
    write(repo, "tools/check_repo_allow.txt", "first-person docs/A.md  # test\n")
    assert check_repo.run_checks(repo) == []


# cli
def test_main_prints_failures_and_exits_one(repo, capsys):
    write(repo, "docs/A.md", "We did it.\n")
    assert check_repo.main(["--root", str(repo)]) == 1
    assert "first-person: docs/A.md:1:" in capsys.readouterr().out


def test_main_exits_zero_when_clean(repo, capsys):
    assert check_repo.main(["--root", str(repo)]) == 0
    assert "all checks passed" in capsys.readouterr().out


def test_inside_a_git_repo_only_tracked_files_are_checked(repo):
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    write(repo, "docs/tracked.md", "# ok\n")
    write(repo, "docs/untracked.md", "We did it.\n")
    subprocess.run(["git", "add", "docs/tracked.md"], cwd=repo, check=True)
    assert check_repo.tracked_files(repo) == ["docs/tracked.md"]


def test_the_real_repo_passes_every_check():
    assert check_repo.run_checks(check_repo.find_repo_root()) == []
