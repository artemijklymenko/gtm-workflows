"""Facts -> score -> brief -> checks (with one retry) -> a proposal for the review queue."""
from .checks import run_checks
from .model_interface import build_facts, standin_writer
from .scorer import score_account


def generate_checked(writer, facts, cfg):
    """Write a brief and check it. On failure retry up to max_retries, telling the writer what failed.

    Returns (brief, check_result, attempts). A brief that still fails is returned, not hidden.
    """
    note, attempts = "", 0
    while True:
        attempts += 1
        brief = writer(facts, cfg, note)
        result = run_checks(brief, facts, cfg)
        if result["passed"] or attempts > cfg["brief_limits"]["max_retries"]:
            return brief, result, attempts
        note = "\nYour previous brief failed these checks. Fix them and keep every other rule:\n" + \
               "\n".join(f"- {x['detail']}" for x in result["failures"])


def fields_to_write(scored, brief):
    """The exact CRM fields an approval would write. Recomputed after any edit."""
    return {
        "fit_tier": scored["tier"],
        "fit_score": scored["score"],
        "fit_reasons": "; ".join(scored["reasons"]),
        "account_brief": brief["summary"] + "\n" + "\n".join(brief["why_this_tier"]),
        "review_status": "approved",
    }


def make_proposal(acct, rubric, cfg, segment_names, facts_as_of, writer=standin_writer):
    """Everything the reviewer needs, plus the exact fields that would be written to the CRM."""
    scored = score_account(acct, rubric, cfg)
    facts = build_facts(acct, scored, segment_names, facts_as_of)
    brief, checks, attempts = generate_checked(writer, facts, cfg)
    return {
        "proposal_id": f"P-{acct['account_id']}",
        "account_id": acct["account_id"],
        "status": "pending",
        "scored": {k: scored[k] for k in ("score", "tier", "reasons", "flags")},
        "facts": facts,
        "brief": brief,
        "checks": checks,
        "attempts": attempts,
        "fields_to_write": fields_to_write(scored, brief),
        "prompt_version": cfg["review"]["prompt_version"],
    }
