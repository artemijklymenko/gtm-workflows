"""Facts -> score -> brief -> checks (with one retry) -> a proposal for the review queue."""
from .checks import run_checks
from .model_interface import build_facts, standin_writer
from .scorer import score_account
from .shadow import shadow_record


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


def fields_to_write(brief):
    """The exact CRM fields an approval would write. Recomputed after any edit.

    SHADOW MODE: no fit tier, score or reasons. Only the brief text and the review status.
    """
    brief = brief if isinstance(brief, dict) else {}
    qs = brief.get("questions_for_first_call")
    qs = [x for x in qs if isinstance(x, str)] if isinstance(qs, list) else []
    text = [x if isinstance(x, str) else "" for x in (brief.get("headline"), brief.get("summary"))]
    text += ["Questions for the first call:"] + [f"- {q}" for q in qs]
    return {"account_brief": "\n".join(text), "review_status": "approved"}


def make_proposal(acct, rubric, cfg, segment_names, facts_as_of, writer=standin_writer):
    """Everything the reviewer needs, plus the exact fields that would be written to the CRM."""
    scored = score_account(acct, rubric, cfg)
    facts = build_facts(acct, scored, segment_names, facts_as_of)
    brief, checks, attempts = generate_checked(writer, facts, cfg)
    return {
        "proposal_id": f"P-{acct['account_id']}",
        "account_id": acct["account_id"],
        "status": "pending",
        "shadow": shadow_record(scored, rubric, facts_as_of),
        "facts": facts,
        "brief": brief,
        "checks": checks,
        "attempts": attempts,
        "fields_to_write": fields_to_write(brief),
        "prompt_version": cfg["review"]["prompt_version"],
    }
