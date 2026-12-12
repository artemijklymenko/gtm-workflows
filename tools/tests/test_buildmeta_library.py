"""A shared library at the repo root is a build too, and `ai_step` overrides the group default."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import buildmeta  # noqa: E402


def test_a_root_level_library_is_found_and_valid():
    root = buildmeta.find_repo_root()
    builds = {b["name"]: b for b in buildmeta.load_builds(root)}
    assert builds["agentkit"]["group"] == "library"
    assert builds["agentkit"]["path"] == "agentkit"


def test_ai_step_flag_wins_over_the_group_default():
    assert buildmeta.has_ai_step({"group": "agents"}) is True
    assert buildmeta.has_ai_step({"group": "agents", "ai_step": False}) is False
    assert buildmeta.has_ai_step({"group": "workflows"}) is False
    assert buildmeta.has_ai_step({"group": "library", "ai_step": True}) is True
