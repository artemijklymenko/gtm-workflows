"""Text for tasks, notes and the suggested opening line. Built only from what the person did and asked."""

TIMELINE_WORDS = {"within_3_months": "within three months", "three_to_six_months": "in three to six months", "six_to_twelve_months": "in six to twelve months", "no_timeline": "with no set timeline"}
TOOL_WORDS = {"spreadsheets": "spreadsheets", "legacy_scheduling_software": "older scheduling software", "competitor_tool": "another vendor's scheduling tool", "in_house_tool": "an in-house tool", "none": "no scheduling tool"}


def share_pct(minutes, duration):
    return round(100 * min(minutes, duration) / duration) if duration else 0


def opening_line(reg, webinar_title, duration):
    """Only facts from the record: the question, the poll answers, the time watched. Fixed words are the template."""
    parts = []
    if reg["question"]:
        parts.append(f'You asked "{reg["question"]}" during the webinar "{webinar_title}".')
    else:
        pct = share_pct(reg["minutes"], duration)
        parts.append(f'You stayed for most of the webinar "{webinar_title}".' if pct >= 80 else f'You joined the webinar "{webinar_title}".')
    if reg["poll_replacing"] == "yes":
        parts.append("You said you are replacing your current tool.")
    elif reg["poll_replacing"] == "evaluating":
        parts.append("You said you are evaluating a new tool.")
    if reg["poll_timeline"] in TIMELINE_WORDS and reg["poll_timeline"] != "no_timeline":
        parts.append(f"You expect to decide {TIMELINE_WORDS[reg['poll_timeline']]}.")
    if reg["poll_current_tool"] in TOOL_WORDS:
        parts.append(f"The poll says the current tool is {TOOL_WORDS[reg['poll_current_tool']]}.")
    parts.append("Would a short call help?")
    return " ".join(parts)


def facts(reg, duration):
    """The record as a list of plain statements for a task body."""
    out = []
    if reg["attended"]:
        out.append(f"Attended {reg['minutes']} of {duration} minutes ({share_pct(reg['minutes'], duration)}%).")
    else:
        out.append("Registered, did not attend.")
    if reg["question"]:
        out.append(f'Asked: "{reg["question"]}"')
    if reg["poll_replacing"]:
        out.append(f"Poll, replacing the current tool: {reg['poll_replacing']}.")
    if reg["poll_timeline"]:
        out.append(f"Poll, decision timeline: {reg['poll_timeline']}.")
    if reg["poll_current_tool"]:
        out.append(f"Poll, tool today: {reg['poll_current_tool']}.")
    return out


def question_topic(q, cfg):
    """First topic in config order whose keyword appears in the question. Empty question gives an empty topic."""
    t = (q or "").lower()
    if not t:
        return ""
    for topic, kws in cfg["question_topics"].items():
        if any(k in t for k in kws):
            return topic
    return "other"
