"""The front page map and start-here table cannot drift from the builds that exist."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import buildmeta  # noqa: E402

ROOT = buildmeta.find_repo_root()
README = (ROOT / "README.md").read_text(encoding="utf-8")


def mermaid_block() -> str:
    match = re.search(r"```mermaid\n(.*?)```", README, re.S)
    assert match, "the front page has no mermaid map"
    return match.group(1)


def test_every_build_is_on_the_map_exactly_once():
    node_lines = [line for line in mermaid_block().splitlines() if "subgraph" not in line]
    labels = [label for line in node_lines for label in re.findall(r'\["([^"]+)"\]', line)]
    titles = [b["title"] for b in buildmeta.load_builds(ROOT)]
    assert sorted(labels) == sorted(titles)


def test_every_map_stage_is_connected():
    block = mermaid_block()
    stages = re.findall(r"subgraph (\w+)\[", block)
    flow = " ".join(line for line in block.splitlines() if "-->" in line or "-.->" in line)
    assert all(stage in flow for stage in stages), stages


def test_start_here_links_point_at_real_builds():
    section = README.split("## Start here", 1)[1].split("## The builds", 1)[0]
    paths = {b["path"] for b in buildmeta.load_builds(ROOT)}
    links = re.findall(r"\]\(([^)]+)/\)", section)
    assert links and all(link in paths for link in links), links


def test_the_front_page_stays_short_enough_to_skim():
    assert len(README.splitlines()) <= 200
