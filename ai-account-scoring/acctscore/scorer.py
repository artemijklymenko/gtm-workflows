"""Score one account from the rubric file: score, tier, reasons in plain words."""
from .features import account_labels
from .evaluate import tier_for
from .rubric import score_from_points

PHRASES = {
    "field_workers": "{v} field workers",
    "number_of_sites": "{v} sites",
    "field_worker_share": "field workers are {v} of headcount",
    "current_tooling": "current tooling: {v}",
    "hiring_field_staff": "hiring field staff: {v}",
    "size_in_segment": "{v} end of its segment's size range",
}


def phrase(attr, label):
    """Plain-words description of one attribute value."""
    return PHRASES[attr].format(v=label.replace("_", " "))


def score_account(acct, rubric, cfg):
    """Return dict: score, tier, reasons (strongest first), flags, labels.

    Same account and same rubric always give the same answer. Missing fields
    score 0 and are listed in flags so a reader knows the score is partial.
    """
    labels = account_labels(acct, cfg, rubric["size_in_segment_cuts"])
    attrs = rubric["attributes"]
    contrib = []
    for attr, label in labels.items():
        pts = attrs.get(attr, {}).get(label, {}).get("points", 0)
        if pts != 0:
            contrib.append((abs(pts), attr, label, pts))
    contrib.sort(key=lambda x: (-x[0], x[1]))
    reasons = [f"{phrase(a, l)} ({p:+d} points)" for _, a, l, p in contrib[: cfg["scorer"]["top_reasons"]]]
    if not reasons:
        reasons = ["no rubric attribute moves this account up or down"]
    flags = [f"{a} is missing: not scored" for a, l in labels.items() if l == "missing"]
    fw = acct.get("field_workers")
    if fw is not None and fw < cfg["scorer"]["min_field_workers_for_qualified"]:
        flags.append(f"fewer than {cfg['scorer']['min_field_workers_for_qualified']} field workers: below the Qualified-stage minimum")
    if str(acct.get("is_customer", "")).lower() == "true":
        flags.append("already a customer: new-account scoring may not apply; route to account management")
    if not rubric.get("reviewed_by"):
        flags.append("rubric has not been reviewed by a person yet")
    score = score_from_points(labels, attrs)
    return {"account_id": acct["account_id"], "score": score,
            "tier": tier_for(score, rubric["tiers"]), "reasons": reasons,
            "flags": flags, "labels": labels}
