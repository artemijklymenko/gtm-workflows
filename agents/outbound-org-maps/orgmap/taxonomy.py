"""The vocabulary: functions, seniority levels, purchase roles, the two model schemas and the role rule.

The role table at the bottom is the written rule from DESIGN.md. The generator uses it for its truth. The hand labels
in evals/cases.yaml follow the same table. The classifier baseline does not import it.
"""
FUNCTIONS = ("general_management", "operations", "finance", "hr", "it", "procurement", "legal", "commercial",
             "admin_support", "other", "unknown")
SENIORITY = ("c_level", "vp", "director", "manager", "individual", "junior", "unknown")
ROLES = ("budget_owner", "problem_owner", "user", "technical_evaluator", "procurement_legal", "executive_sponsor",
         "executive_assistant", "not_relevant", "unclear")
RELEVANT_ROLES = ("budget_owner", "problem_owner", "user", "technical_evaluator", "procurement_legal", "executive_sponsor")
SENIORITY_RANK = {"unknown": 0, "junior": 1, "individual": 2, "manager": 3, "director": 4, "vp": 5, "c_level": 6}
ROLE_LABELS = {"budget_owner": "Budget owner", "problem_owner": "Owns the problem", "user": "User",
               "technical_evaluator": "Technical evaluator", "procurement_legal": "Procurement or legal",
               "executive_sponsor": "Executive sponsor", "executive_assistant": "Executive assistant",
               "not_relevant": "Not relevant", "unclear": "Unclear"}

CLASSIFY_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["function", "seniority", "role", "confidence", "reason", "quote"],
    "properties": {
        "function": {"type": "string", "enum": list(FUNCTIONS)},
        "seniority": {"type": "string", "enum": list(SENIORITY)},
        "role": {"type": "string", "enum": list(ROLES)},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string", "maxLength": 160},
        "quote": {"type": "string", "maxLength": 160},
    },
}

DRAFT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["cannot_draft", "opener", "reason"],
    "properties": {
        "cannot_draft": {"type": "boolean"},
        "opener": {"type": "string", "maxLength": 700},
        "reason": {"type": "string", "maxLength": 160},
    },
}

SIGNAL_TYPES = ("new_operations_leader", "new_site_opened", "hiring_field_staff", "relevant_post")


def role_rule(function, seniority, kind=""):
    """The written rule. `kind` is 'support' for help desk style IT roles, 'assistant' for an executive assistant,
    'vague' when the title cannot place the person."""
    if kind == "vague":
        return "unclear"
    if kind == "assistant":
        return "executive_assistant"
    if seniority == "junior":
        return "not_relevant"
    if function == "general_management":
        return "executive_sponsor" if seniority in ("c_level", "vp") else "not_relevant"
    if function == "operations":
        if seniority in ("c_level", "vp"):
            return "executive_sponsor"
        if seniority in ("director", "manager"):
            return "problem_owner"
        return "user"
    if function == "finance":
        return "budget_owner" if seniority in ("c_level", "vp", "director") else "not_relevant"
    if function == "it":
        return "not_relevant" if kind == "support" else "technical_evaluator"
    if function in ("procurement", "legal"):
        return "procurement_legal"
    return "not_relevant"
