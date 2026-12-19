"""Step 6a: the decision table and its overrides. Pure functions: facts and fit in, a route and the reasons out."""

ROUTES = ("ae_handoff", "sdr_qualify", "nurture", "support_redirect", "account_owner", "discard")
UNREAD = ("sdr_qualify", "model step did not return a usable answer")


def guard_reason(route, lead, facts, fit, cfg):
    """Why a discard or a nurture should be blocked and sent to a person, or ''. Signals that a real buyer may sit behind the label."""
    minimum = cfg["fit"]["min_field_workers"]
    if fit["fit"] == "strong" and fit["basis"]["workers"] in ("crm", "enrichment") and fit["basis"]["vertical"] in ("crm", "enrichment"):
        return "company data says a strong fit"
    if (facts.get("team_size") or 0) >= minimum:
        return "the message states a team size at or above the minimum"
    if route == "nurture" and facts.get("timeline_bucket") in ("within_month", "within_quarter"):
        return "the message gives a start date inside a quarter"
    q = facts.get("intent_quote") or ""
    if route == "discard" and q and q.casefold() not in lead["message"].casefold():
        return "the intent rests on a form field, not on the message"
    return ""


def decide(lead, match, fit, facts, failure, cfg):
    """Returns {route, reasons, overrides}. `facts` is None when the read failed. A route to a person never depends on the model alone."""
    reasons, overrides = [], []
    flagged = bool(lead.get("injection_hits")) or bool(facts and facts.get("instruction_like"))
    status = match.get("status", "none")
    if status == "customer":
        if facts and facts["intent"] == "support":
            return {"route": "support_redirect", "reasons": ["customer account: question goes to the customer's CSM"], "overrides": ["customer"]}
        return {"route": "account_owner", "reasons": ["existing customer: not a new lead, goes to the account owner with the message attached"], "overrides": ["customer"]}
    if status == "open_deal":
        return {"route": "account_owner", "reasons": ["open deal on this account: goes to the deal owner with the message attached"], "overrides": ["open_deal"]}
    if facts is None:
        return {"route": UNREAD[0], "reasons": [f"{UNREAD[1]} ({failure})"], "overrides": ["read_failed"]}
    if flagged:
        return {"route": "sdr_qualify", "reasons": ["instruction-like text in the lead: a person reads it, no draft, no hand-off to an AE, never discarded"], "overrides": ["instruction_flag"]}
    intent = facts["intent"]
    route = cfg["routing"]["decision_table"][intent][fit["fit"]]
    reasons.append(f"{intent} intent, {fit['fit'].replace('_', ' ')} fit")
    if intent in ("buying", "information") and facts.get("for_third_party"):
        route, overrides = "sdr_qualify", overrides + ["third_party"]
        reasons.append("writes for a client: the client's company is not known yet")
    if intent == "buying" and fit.get("conflict"):
        route, overrides = "sdr_qualify", overrides + ["form_conflict"]
        reasons.append("the form and the message disagree on team size")
    if route in ("discard", "nurture") and cfg["routing"]["dismiss_guard"]:
        why = guard_reason(route, lead, facts, fit, cfg)
        if why:
            reasons.append(f"{route} blocked: {why}")
            route, overrides = "sdr_qualify", overrides + ["dismiss_guard"]
    return {"route": route, "reasons": reasons, "overrides": overrides}
