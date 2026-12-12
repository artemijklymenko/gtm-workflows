from agentkit.model import ModelResult
from agentkit.evals import load_cases
from orgmap.common import BUILD, load_config
from orgmap.evalrun import draft_grader


def grade_with(opener, case_id):
    """Grade a hand-written opener against one draft eval case with the real grader."""
    case = next(c for c in load_cases(BUILD / "evals" / "cases.yaml") if c["id"] == case_id)
    return draft_grader({"cannot_draft": False, "opener": opener, "reason": "x"}, case["expect"], case)
