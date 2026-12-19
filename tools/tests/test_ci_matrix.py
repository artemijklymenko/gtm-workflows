import json

from conftest import make_build

import ci_matrix


def matrix(repo):
    return ci_matrix.build_matrix(repo)["include"]


def test_defaults(repo):
    make_build(repo)
    (entry,) = matrix(repo)
    assert entry == {
        "name": "demo-build",
        "path": "workflows/demo-build",
        "install": "pip install -r workflows/demo-build/requirements.txt",
        "test": "python -m pytest workflows/demo-build -q",
        "run": "python workflows/demo-build/run.py",
        "extra_steps": "",
        "workdir": ".",
        "timeout_minutes": 30,
        "skip_diff_check": False,
    }


def test_ci_keys_are_honoured(repo):
    make_build(repo, extra_yaml="ci:\n  timeout_minutes: 20\n  skip_diff_check: true\n  extra_steps:\n    - python workflows/demo-build/check.py\n    - echo done\n")
    (entry,) = matrix(repo)
    assert entry["timeout_minutes"] == 20 and entry["skip_diff_check"] is True
    assert entry["extra_steps"] == "python workflows/demo-build/check.py\necho done"


def test_run_from_folder_rewrites_commands_to_run_inside_the_build(repo):
    make_build(repo, extra_yaml="ci:\n  run_from_folder: true\n  extra_steps:\n    - python workflows/demo-build/hubspot/check.py --check\n")
    (entry,) = matrix(repo)
    assert entry["workdir"] == "workflows/demo-build"
    assert entry["test"] == "python -m pytest . -q"
    assert entry["run"] == "python run.py"
    assert entry["extra_steps"] == "python hubspot/check.py --check"
    assert entry["install"] == "pip install -r workflows/demo-build/requirements.txt"


def test_relative_rewrite_leaves_similar_names_alone():
    assert ci_matrix.relative_to_folder("python -m pytest workflows/a-b-c -q", "workflows/a-b") == "python -m pytest workflows/a-b-c -q"


def test_entries_are_sorted_by_name_and_cover_both_groups(repo):
    make_build(repo, name="zz-last")
    make_build(repo, name="aa-first", group="agents")
    assert [e["name"] for e in matrix(repo)] == ["aa-first", "zz-last"]


def test_no_builds_gives_an_empty_matrix(repo):
    assert matrix(repo) == []


def test_main_prints_one_line_of_json(repo, capsys):
    make_build(repo)
    assert ci_matrix.main(["--root", str(repo)]) == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and json.loads(out)["include"][0]["name"] == "demo-build"


def test_an_invalid_build_fails_without_a_traceback(repo, capsys):
    make_build(repo, theme="Nope")
    assert ci_matrix.main(["--root", str(repo)]) == 1
    assert "ci_matrix:" in capsys.readouterr().err


def test_the_real_matrix_lists_every_build_folder():
    include = ci_matrix.build_matrix(ci_matrix.find_repo_root())["include"]
    names = {e["name"] for e in include}
    root = ci_matrix.find_repo_root()
    folders = {p.parent.name for g in ("workflows", "agents") for p in (root / g).glob("*/build.yaml")}
    libraries = {p.parent.name for p in root.glob("*/build.yaml") if p.parent.name not in ("workflows", "agents")}
    assert names == folders | libraries and len(include) == len(folders | libraries)


def test_the_real_quote_approval_entry_runs_from_its_folder():
    root = ci_matrix.find_repo_root()
    entry = next(e for e in ci_matrix.build_matrix(root)["include"] if e["name"] == "quote-approval-routing")
    assert entry["workdir"] == "workflows/quote-approval-routing"
    assert entry["run"] == "python scripts/exhaustive_check.py"
    assert entry["extra_steps"] == "python hubspot/render_formulas.py --check"


def test_names_option_lists_every_build_on_one_line(repo, capsys):
    make_build(repo, name="bb-two")
    make_build(repo, name="aa-one", group="agents")
    assert ci_matrix.main(["--root", str(repo), "--names"]) == 0
    assert capsys.readouterr().out == "aa-one bb-two\n"


def test_commands_option_gives_one_shell_line_per_command(repo, capsys):
    make_build(repo, extra_yaml="ci:\n  run_from_folder: true\n  extra_steps:\n    - python workflows/demo-build/check.py\n")
    assert ci_matrix.main(["--root", str(repo), "--commands", "test"]) == 0
    assert capsys.readouterr().out == '(cd "workflows/demo-build" && python -m pytest . -q)\n'
    assert ci_matrix.main(["--root", str(repo), "--commands", "run"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        '(cd "workflows/demo-build" && python run.py)',
        '(cd "workflows/demo-build" && python check.py)',
    ]


def test_commands_option_can_pick_one_build_and_fails_on_an_unknown_one(repo, capsys):
    make_build(repo, name="aa-one")
    make_build(repo, name="bb-two")
    assert ci_matrix.main(["--root", str(repo), "--commands", "test", "--only", "bb-two"]) == 0
    assert capsys.readouterr().out.count("\n") == 1
    assert ci_matrix.main(["--root", str(repo), "--commands", "test", "--only", "nope"]) == 1
    assert "no build named nope" in capsys.readouterr().err
