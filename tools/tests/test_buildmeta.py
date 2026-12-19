import pytest
import yaml
from conftest import GOOD, build_yaml, make_build

import buildmeta


def meta_for(root, **overrides):
    folder = make_build(root, **overrides)
    return yaml.safe_load((folder / "build.yaml").read_text(encoding="utf-8")), folder


def test_a_complete_file_has_no_problems(repo):
    meta, folder = meta_for(repo)
    assert buildmeta.validate(meta, folder, repo) == []


@pytest.mark.parametrize("key", buildmeta.REQUIRED)
def test_each_required_key_is_required(repo, key):
    meta, folder = meta_for(repo)
    del meta[key]
    assert any(f"missing key '{key}'" in e for e in buildmeta.validate(meta, folder, repo))


def test_unknown_keys_are_rejected(repo):
    meta, folder = meta_for(repo)
    meta["colour"] = "blue"
    assert "unknown key 'colour'" in buildmeta.validate(meta, folder, repo)


def test_name_must_match_the_folder(repo):
    meta, folder = meta_for(repo)
    meta["name"] = "other-name"
    assert any("must equal the folder name" in e for e in buildmeta.validate(meta, folder, repo))


def test_group_must_match_the_parent_folder(repo):
    meta, folder = meta_for(repo)
    meta["group"] = "agents"
    assert any("does not match the parent folder" in e for e in buildmeta.validate(meta, folder, repo))


def test_theme_must_be_one_of_the_five(repo):
    meta, folder = meta_for(repo, theme="Misc")
    assert any("theme 'Misc'" in e for e in buildmeta.validate(meta, folder, repo))


@pytest.mark.parametrize("theme", buildmeta.THEMES)
def test_every_listed_theme_is_accepted(repo, theme):
    meta, folder = meta_for(repo, theme=theme)
    assert buildmeta.validate(meta, folder, repo) == []


@pytest.mark.parametrize("title,ok", [("One", False), ("Two words", True), ("Five words are just fine", True), ("This one really has six words", False)])
def test_title_length_is_two_to_five_words(repo, title, ok):
    meta, folder = meta_for(repo, title=title)
    assert (buildmeta.validate(meta, folder, repo) == []) is ok


def test_summary_is_at_most_thirty_words(repo):
    meta, folder = meta_for(repo, summary=" ".join(["word"] * 31))
    assert any("summary has 31 words" in e for e in buildmeta.validate(meta, folder, repo))
    meta["summary"] = " ".join(["word"] * 30)
    assert buildmeta.validate(meta, folder, repo) == []


def test_teams_must_be_a_list(repo):
    meta, folder = meta_for(repo)
    meta["teams"] = "Sales"
    assert any("'teams' must be a non-empty list" in e for e in buildmeta.validate(meta, folder, repo))
    meta["teams"] = []
    assert any("'teams' must be a non-empty list" in e for e in buildmeta.validate(meta, folder, repo))


def test_run_command_must_point_at_an_existing_script(repo):
    meta, folder = meta_for(repo)
    (folder / "run.py").unlink()
    assert any("script that does not exist" in e for e in buildmeta.validate(meta, folder, repo))


def test_commands_must_name_the_build_path(repo):
    meta, folder = meta_for(repo, run="python workflows/another/run.py")
    assert any("must refer to the build path" in e for e in buildmeta.validate(meta, folder, repo))


def test_commands_must_start_with_python(repo):
    meta, folder = meta_for(repo, test="pytest workflows/demo-build")
    assert any("must start with 'python '" in e for e in buildmeta.validate(meta, folder, repo))


def test_unknown_ci_key_and_wrong_types_are_rejected(repo):
    meta, folder = meta_for(repo)
    meta["ci"] = {"speed": 3, "timeout_minutes": "ten", "run_from_folder": "yes", "extra_steps": "one"}
    errors = buildmeta.validate(meta, folder, repo)
    assert any("unknown ci key 'speed'" in e for e in errors)
    assert any("'timeout_minutes' must be int" in e for e in errors)
    assert any("'run_from_folder' must be bool" in e for e in errors)
    assert any("'extra_steps' must be list" in e for e in errors)


def test_a_boolean_is_not_a_timeout(repo):
    meta, folder = meta_for(repo)
    meta["ci"] = {"timeout_minutes": True}
    assert any("must be int" in e for e in buildmeta.validate(meta, folder, repo))


def test_valid_ci_block_is_accepted(repo):
    meta, folder = meta_for(repo)
    meta["ci"] = {"extra_steps": ["python workflows/demo-build/run.py"], "timeout_minutes": 20, "run_from_folder": True, "skip_diff_check": True}
    assert buildmeta.validate(meta, folder, repo) == []


def test_a_file_that_is_not_a_mapping_is_rejected(repo):
    folder = make_build(repo)
    assert buildmeta.validate(["a", "list"], folder, repo) == ["build.yaml must be a mapping of keys to values"]


def test_load_builds_reports_every_problem_at_once(repo):
    make_build(repo, name="aa-one", theme="Nope")
    make_build(repo, name="bb-two", title="X")
    with pytest.raises(ValueError) as err:
        buildmeta.load_builds(repo)
    text = str(err.value)
    assert "aa-one" in text and "bb-two" in text


def test_load_builds_reports_broken_yaml(repo):
    folder = make_build(repo)
    (folder / "build.yaml").write_text("name: [unclosed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid YAML"):
        buildmeta.load_builds(repo)


def test_load_builds_finds_both_groups_and_adds_the_path(repo):
    make_build(repo, name="one-wf")
    make_build(repo, name="two-ag", group="agents")
    builds = buildmeta.load_builds(repo)
    assert [b["path"] for b in builds] == ["agents/two-ag", "workflows/one-wf"]


def test_no_builds_is_not_an_error(repo):
    assert buildmeta.load_builds(repo) == []


def test_ai_step_follows_the_group():
    assert buildmeta.has_ai_step({"group": "agents"}) and not buildmeta.has_ai_step({"group": "workflows"})


def test_find_repo_root_walks_up_to_the_data_marker(repo):
    deep = repo / "workflows" / "x" / "y"
    deep.mkdir(parents=True)
    assert buildmeta.find_repo_root(deep) == repo.resolve()


def test_find_repo_root_fails_clearly(tmp_path):
    with pytest.raises(FileNotFoundError, match="repo root not found"):
        buildmeta.find_repo_root(tmp_path)


def test_the_fixture_values_are_valid():
    assert yaml.safe_load(build_yaml())["name"] == GOOD["name"]


@pytest.mark.parametrize("value", ["0", "-1", "true", "first", "1.5"])
def test_featured_must_be_a_whole_number_from_one(repo, value):
    make_build(repo, extra_yaml=f"featured: {value}\n")
    with pytest.raises(ValueError, match="featured"):
        buildmeta.load_builds(repo)


def test_two_builds_cannot_share_a_featured_place(repo):
    make_build(repo, name="one-build", extra_yaml="featured: 1\n")
    make_build(repo, name="two-build", title="Two build", extra_yaml="featured: 1\n")
    with pytest.raises(ValueError, match="share a 'featured' place: 1"):
        buildmeta.load_builds(repo)


@pytest.mark.parametrize("sample, message", [
    ('sample: "README.md"\n', "must have a 'label' and a 'path'"),
    ('sample:\n  label: "The policy"\n', "must have a 'label' and a 'path'"),
    ('sample:\n  label: "The policy"\n  path: "missing.md"\n', "was not found in the build folder"),
    ('sample:\n  label: "The policy"\n  path: "../other/README.md"\n', "was not found in the build folder"),
    ('sample:\n  label: "One two three four five six"\n  path: "README.md"\n', "five words or fewer"),
])
def test_sample_must_name_a_file_inside_the_build(repo, sample, message):
    make_build(repo, extra_yaml=sample)
    with pytest.raises(ValueError, match=message):
        buildmeta.load_builds(repo)


def test_a_valid_sample_is_accepted(repo):
    make_build(repo, extra_yaml='sample:\n  label: "The policy"\n  path: "README.md"\n')
    assert buildmeta.load_builds(repo)[0]["sample"] == {"label": "The policy", "path": "README.md"}
