"""The front page and the map cannot drift from the builds that exist."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import buildmeta  # noqa: E402

ROOT = buildmeta.find_repo_root()
README = (ROOT / "README.md").read_text(encoding="utf-8")
MAP = (ROOT / "docs" / "MAP.md").read_text(encoding="utf-8")
BUILDS = buildmeta.load_builds(ROOT)


def mermaid_block() -> str:
    match = re.search(r"```mermaid\n(.*?)```", MAP, re.S)
    assert match, "docs/MAP.md has no mermaid map"
    return match.group(1)


def test_every_build_is_on_the_map_exactly_once():
    node_lines = [line for line in mermaid_block().splitlines() if "subgraph" not in line]
    labels = [label for line in node_lines for label in re.findall(r'\["([^"]+)"\]', line)]
    assert sorted(labels) == sorted(b["title"] for b in BUILDS)


def test_every_map_stage_is_connected():
    block = mermaid_block()
    stages = re.findall(r"subgraph (\w+)\[", block)
    flow = " ".join(line for line in block.splitlines() if "-->" in line or "-.->" in line)
    assert all(stage in flow for stage in stages), stages


def test_the_front_page_features_the_five_builds_it_says_it_does():
    section = README.split("## Start here", 1)[1].split("### All", 1)[0]
    assert section.lstrip().startswith("Five builds to open first.")
    rows = re.findall(r"^\| \[[^\]]+\]\(([^)]+)/\)", section, re.M)
    featured = sorted((b for b in BUILDS if "featured" in b), key=lambda b: b["featured"])
    assert rows == [b["path"] for b in featured] and len(rows) == 5


def test_the_front_page_links_every_build_and_the_map():
    for build in BUILDS:
        assert f"]({build['path']}/)" in README, build["name"]
    assert f"### All {len(BUILDS)} builds" in README and "(docs/MAP.md)" in README


def test_the_front_page_stays_short_enough_to_skim():
    assert len(README.splitlines()) <= 120
