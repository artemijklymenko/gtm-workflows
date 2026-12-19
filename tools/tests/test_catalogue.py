import json

import pytest
from conftest import make_build

import catalogue


def test_empty_repo_writes_a_catalogue_that_says_so(repo):
    assert catalogue.main(["--root", str(repo)]) == 0
    assert "No builds are listed yet." in (repo / "docs" / "CATALOGUE.md").read_text(encoding="utf-8")
    assert json.loads((repo / "docs" / "catalogue.json").read_text(encoding="utf-8")) == {"builds": []}


def test_builds_are_grouped_by_theme_in_the_fixed_order(repo):
    make_build(repo, name="aa-pay", theme="Planning and pay")
    make_build(repo, name="bb-cust", theme="Customers and partners", title="Customer build")
    make_build(repo, name="cc-cash", theme="Quote to cash", title="Cash build")
    text = catalogue.catalogue_md(__import__("buildmeta").load_builds(repo))
    order = [text.index(f"## {t}") for t in ("Planning and pay", "Quote to cash", "Customers and partners")]
    assert order == sorted(order)
    assert "## Leads and pipeline" not in text


def test_the_title_links_to_the_folder_and_ai_step_is_shown(repo):
    make_build(repo, name="aa-agent", group="agents", title="Agent build")
    make_build(repo, name="bb-flow", title="Flow build")
    text = catalogue.catalogue_md(__import__("buildmeta").load_builds(repo))
    assert "[Agent build](../agents/aa-agent/)" in text and "[Flow build](../workflows/bb-flow/)" in text
    agent_row = next(line for line in text.splitlines() if "Agent build" in line)
    flow_row = next(line for line in text.splitlines() if "Flow build" in line)
    assert agent_row.endswith("| Yes |") and flow_row.endswith("| No |")


def test_pipes_in_text_cannot_break_a_table(repo):
    make_build(repo, headline_result="A | B")
    text = catalogue.catalogue_md(__import__("buildmeta").load_builds(repo))
    assert "A \\| B" in text


def test_readme_block_replaces_only_the_marked_part(repo):
    make_build(repo)
    assert catalogue.main(["--root", str(repo)]) == 0
    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# Repo\n") and readme.rstrip().endswith("Footer line.")
    assert "- **Planning and pay.** [Demo build](workflows/demo-build/)" in readme and "### All 1 builds" in readme


def test_featured_builds_get_the_table_in_their_stated_order(repo):
    make_build(repo, name="aa-last", title="Last build", extra_yaml="featured: 2\n")
    make_build(repo, name="zz-first", title="First build", extra_yaml="featured: 1\n")
    make_build(repo, name="mm-plain", title="Plain build")
    block = catalogue.readme_block(__import__("buildmeta").load_builds(repo))
    rows = [line for line in block.splitlines() if line.startswith("| [")]
    assert [row.split("]")[0] for row in rows] == ["| [First build", "| [Last build"]
    assert "### All 3 builds" in block and "[Plain build](workflows/mm-plain/)" in block


def test_no_featured_build_means_no_table(repo):
    make_build(repo)
    assert "| Build |" not in catalogue.readme_block(__import__("buildmeta").load_builds(repo))


def test_check_passes_after_a_write_and_fails_when_stale(repo, capsys):
    make_build(repo)
    assert catalogue.main(["--root", str(repo), "--check"]) == 1
    assert catalogue.main(["--root", str(repo)]) == 0
    assert catalogue.main(["--root", str(repo), "--check"]) == 0
    make_build(repo, name="second-build", title="Second build")
    assert catalogue.main(["--root", str(repo), "--check"]) == 1
    assert "out of date" in capsys.readouterr().err


def test_check_does_not_write(repo):
    make_build(repo)
    catalogue.main(["--root", str(repo), "--check"])
    assert not (repo / "docs" / "CATALOGUE.md").exists()


def test_a_second_write_changes_nothing(repo, capsys):
    make_build(repo)
    catalogue.main(["--root", str(repo)])
    first = {p.name: p.read_bytes() for p in (repo / "docs").iterdir()} | {"README.md": (repo / "README.md").read_bytes()}
    catalogue.main(["--root", str(repo)])
    assert "already up to date" in capsys.readouterr().out
    assert first == {p.name: p.read_bytes() for p in (repo / "docs").iterdir()} | {"README.md": (repo / "README.md").read_bytes()}


def test_missing_markers_fail_with_a_clear_message(repo, capsys):
    (repo / "README.md").write_text("# No markers\n", encoding="utf-8")
    assert catalogue.main(["--root", str(repo)]) == 1
    assert "catalogue:start" in capsys.readouterr().err


def test_markers_in_the_wrong_order_fail(repo):
    (repo / "README.md").write_text("<!-- catalogue:end -->\n<!-- catalogue:start -->\n", encoding="utf-8")
    assert catalogue.main(["--root", str(repo)]) == 1


def test_an_invalid_build_stops_the_run_with_its_problem(repo, capsys):
    make_build(repo, theme="Nope")
    assert catalogue.main(["--root", str(repo)]) == 1
    assert "theme 'Nope'" in capsys.readouterr().err


def test_it_copes_with_many_builds(repo):
    for i in range(25):
        make_build(repo, name=f"build-{i:02d}", title=f"Build number {i}")
    assert catalogue.main(["--root", str(repo)]) == 0
    assert len(json.loads((repo / "docs" / "catalogue.json").read_text(encoding="utf-8"))["builds"]) == 25


def test_the_json_row_has_the_ai_flag(repo):
    make_build(repo, name="an-agent", group="agents")
    row = json.loads(catalogue.catalogue_json(__import__("buildmeta").load_builds(repo)))["builds"][0]
    assert row["has_ai_step"] is True and row["path"] == "agents/an-agent"


def test_the_committed_catalogue_matches_the_real_builds():
    assert catalogue.main(["--check"]) == 0


@pytest.mark.parametrize("text", ["a  b", "a\nb", " a b "])
def test_cell_collapses_whitespace(text):
    assert catalogue.cell(text) == " ".join(text.split())


def test_a_featured_build_links_the_one_file_to_open(repo):
    make_build(repo, name="aa-sample", title="Sample build", extra_yaml='featured: 1\nsample:\n  label: "The policy"\n  path: "README.md"\n')
    make_build(repo, name="bb-none", title="No sample", extra_yaml="featured: 2\n")
    block = catalogue.readme_block(__import__("buildmeta").load_builds(repo))
    rows = [line for line in block.splitlines() if line.startswith("| [")]
    assert rows[0].endswith("| [The policy](workflows/aa-sample/README.md) |")
    assert rows[1].endswith("|  |")
    assert "| Open this |" in block
