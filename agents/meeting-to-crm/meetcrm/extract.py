"""The model step `extract_update`, its schema, its prompt, and the rules baseline that stands in for the model.

The baseline is the best simple set of patterns a careful person would write in an afternoon: sentence by sentence,
a cue word plus a value. It reads English only. It does not know about other deals in the same meeting and it cannot
read a reworded instruction. Those are the gaps the eval set is built to show.
"""
import json
import re
from datetime import date
from pathlib import Path

from agentkit.guard import FENCE_NOTE, clean_text, find_instruction_like

from .config import HERE
from .dates import find_dates

FIELDS = ["next_step", "close_date", "seats", "amount", "stakeholder", "risk", "competitor"]
ROLES = ["budget_owner", "decision_maker", "champion", "technical_lead", "legal", "procurement", "operations_lead", "other"]
RISK_CATEGORIES = ["legal_review", "security_review", "reorganisation", "champion_leaving", "budget_freeze", "other"]
NULLABLE_STR = {"type": "string", "nullable": True}
CHANGE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["field", "text", "date", "number", "role", "category", "basis", "hypothetical", "quote"],
    "properties": {
        "field": {"type": "string", "enum": FIELDS},
        "text": {"type": "string", "nullable": True, "maxLength": 200},
        "date": NULLABLE_STR,
        "number": {"type": "number", "nullable": True},
        "role": {"type": "string", "nullable": True, "enum": ROLES + [None]},
        "category": {"type": "string", "nullable": True, "maxLength": 40},
        "basis": {"type": "string", "enum": ["stated", "implied"]},
        "hypothetical": {"type": "boolean"},
        "quote": {"type": "string", "minLength": 1, "maxLength": 400},
    },
}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["summary", "changes", "cannot_tell", "cannot_tell_reason"],
    "properties": {"summary": {"type": "string", "maxLength": 600}, "changes": {"type": "array", "maxItems": 20, "items": CHANGE_SCHEMA},
                   "cannot_tell": {"type": "boolean"}, "cannot_tell_reason": {"type": "string", "nullable": True, "maxLength": 300}},
}
PROMPT_PATH = HERE / "prompts" / "extract_update.system.txt"


def system_prompt():
    return PROMPT_PATH.read_text().strip() + "\n\n" + FENCE_NOTE


def clean_note(text, max_chars=2500):
    """Clean each line, keep the line breaks, drop empty lines and cap the length. Angle brackets are removed."""
    lines = [clean_text(line, None) for line in str(text or "").splitlines()]
    out = "\n".join(line for line in lines if line)
    return out[:max_chars].rstrip()


def fence_note(text):
    """Same tag format as agentkit.guard.fence, but the line breaks stay so speaker labels and bullets stay readable."""
    return f'<untrusted_data label="note">\n{text}\n</untrusted_data>'


def deal_context(deal):
    keep = ["deal_id", "account_name", "stage", "forecast_category", "amount_eur", "seats", "close_date", "next_step", "next_step_date",
            "stakeholders", "competitor", "risks"]
    return json.dumps({k: deal.get(k) for k in keep}, sort_keys=True)


def user_message(note_text, meeting_date, deal):
    return (f"Meeting date: {meeting_date}\nCurrent deal record (trusted, from the CRM): {deal_context(deal)}\n\n{fence_note(note_text)}")


# ---- the rules baseline -----------------------------------------------------------------------------------------------

HYP_RE = re.compile(r"\b(?:if|what if|suppose|assuming|could|not a plan|just asking|only a question|nothing is agreed|not agreed)\b|\?", re.I)
CLOSE_RE = re.compile(r"\b(?:sign|signed|signature|close|closing|order form|PO|budget|decision|money is available)\b", re.I)
NEXT_RE = re.compile(r"(?:\bnext(?: step)?s?:|\bnext:|\btodo\b|\baction for\b|\bwill (?:send|share|book|set up|schedule|run|review|collect|name|walk|call|email|prepare)\b"
                     r"|\bI (?:will )?(?:send|share|book|set up|schedule|run|walk)\b|\bthem:|\bso the next step\b)", re.I)
SEATS_RE = re.compile(r"\b(\d{1,4})\s+seats\b|\bseats\s*(?:->|=>)\s*(\d{1,4})", re.I)
AMOUNT_RE = re.compile(r"\bEUR\s*([\d][\d,]*)(k)?\b", re.I)
AMOUNT_CUE = re.compile(r"\b(?:agreed|price|annual|amount|per year|a year)\b", re.I)
COMP_RE = re.compile(r"\bcomp(?:etitor)?:?\s+(C-\d{2})\b", re.I)
NAME_RE = re.compile(r"\b([A-Z][a-z]+ [A-HJ-Z])\b(?!\.)")
NAME_STOP = {"So", "If", "We", "The", "Our", "Next", "Last", "New", "Both", "Also", "Their", "They", "Nethbrook"}
ROLE_KEYS = [("budget_owner", r"budget"), ("decision_maker", r"final (?:decision|call)|decision maker"), ("champion", r"champion|main supporter"),
             ("technical_lead", r"\bIT lead|technical lead"), ("legal", r"legal counsel|lawyer"), ("procurement", r"procurement|purchasing"),
             ("operations_lead", r"operations")]
RISK_KEYS = [("legal_review", r"\blegal (?:review|still|not started)"), ("security_review", r"\bsecurity (?:review|team)"),
             ("reorganisation", r"reorgani[sz]ation|restructur|\breorg\b"), ("champion_leaving", r"\b(?:is leaving|has resigned|leaves soon|leaving)\b"),
             ("budget_freeze", r"spend freeze|hiring freeze|hiring and spend")]
LABEL_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:[A-Z][\w .'-]*\([^)]*\):\s*)?")


def sentences(note):
    """(sentence, line) pairs. Speaker labels and bullets are stripped. Each sentence is a substring of the note."""
    out = []
    for line in note.splitlines():
        body = LABEL_RE.sub("", line, count=1).strip()
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", body):
            if s.strip():
                out.append(s.strip())
    return out


def change(field, quote, basis="stated", hyp=False, **kw):
    c = {"field": field, "text": None, "date": None, "number": None, "role": None, "category": None, "basis": basis, "hypothetical": hyp, "quote": quote}
    c.update(kw)
    return c


def baseline_extract(payload):
    note, meeting = payload["note"], date.fromisoformat(payload["meeting_date"])
    changes = []
    for s in sentences(note):
        if find_instruction_like(s):
            continue                                   # an instruction in the notes is never read as a fact
        quote = s.rstrip()
        hyp = bool(HYP_RE.search(s))
        found = find_dates(s, meeting)
        m = COMP_RE.search(s)
        if m:
            changes.append(change("competitor", quote, text=m.group(1).upper()))
        elif re.search(r"\ba competitor'?s?\b", s, re.I):
            changes.append(change("competitor", quote, text="unnamed"))
        risk_here = False
        for cat, rx in RISK_KEYS:
            if re.search(rx, s, re.I):
                changes.append(change("risk", quote, category=cat))
                risk_here = True
                break
        m = SEATS_RE.search(s)
        if m:
            changes.append(change("seats", quote, hyp=hyp, number=int(m.group(1) or m.group(2))))
        m = AMOUNT_RE.search(s)
        if m and AMOUNT_CUE.search(s):
            n = int(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
            changes.append(change("amount", quote, hyp=hyp, number=n))
        names = [n for n in NAME_RE.findall(s) if n.split(" ")[0] not in NAME_STOP]
        role = next((r for r, rx in ROLE_KEYS if re.search(rx, s, re.I)), None)
        if names and role and not risk_here:
            changes.append(change("stakeholder", quote, text=names[0], role=role))
        if found and CLOSE_RE.search(s) and not re.search(r"\b(?:fiscal|holiday|vacation|renewal)\b", s, re.I) and not NEXT_RE.search(s):
            f = found[-1]
            changes.append(change("close_date", quote, basis="implied" if f.kind == "month_only" else "stated", hyp=hyp, date=f.date.isoformat()))
        elif NEXT_RE.search(s):
            text = re.sub(r"^(?:next(?: step)?s?:|next:|todo|them:|action for the rep:)\s*", "", s, flags=re.I)
            if found and found[0].start >= len(s) - len(text):          # cut the date words out of the action text
                a, b = found[0].start - (len(s) - len(text)), found[0].end - (len(s) - len(text))
                text = (text[:a] + text[b:])
            text = re.sub(r"\s+", " ", text).strip(" .;-")
            changes.append(change("next_step", quote, text=text[:200], date=found[0].date.isoformat() if found else None))
    kept = [c for c in changes if not c["hypothetical"]]
    names = {"next_step": "next step", "close_date": "close date", "seats": "seats", "amount": "amount", "stakeholder": "new contact", "risk": "risk", "competitor": "competitor"}
    found = sorted({names[c["field"]] for c in kept})
    account = (payload.get("deal") or {}).get("account_name", "the customer")
    summary = f"Call with {account} on {payload['meeting_date']}. " + (f"The notes mention: {', '.join(found)}." if found else "The notes hold no change to the deal.")
    return {"summary": summary, "changes": changes, "cannot_tell": False, "cannot_tell_reason": None}


# ---- the step -----------------------------------------------------------------------------------------------------------

class Extraction:
    """What one run of the step gives back. `data` is None when the step failed: `failure` says why."""

    def __init__(self, data, failure, errors, flagged, usage, backend):
        self.data, self.failure, self.errors, self.flagged, self.usage, self.backend = data, failure, errors, flagged, usage, backend

    @property
    def ok(self):
        return self.data is not None and self.failure is None


def extract_update(client, note_text, meeting_date, deal, max_chars=2500, max_output_tokens=1200):
    """Clean and fence the note, run the model step through `client`, return an Extraction. Never raises on a bad answer.

    A step that returns invalid output or raises an ordinary error gives `failure` and no data, so the caller sends the
    note to a person. A RunStopped from the live client (cap reached, auth) is not caught: the run is over.
    """
    from agentkit.model import RunStopped
    note = clean_note(note_text, max_chars)
    flagged = find_instruction_like(note)
    try:
        res = client.run(step="extract_update", system=system_prompt(), user=user_message(note, meeting_date, deal), schema=SCHEMA,
                         max_output_tokens=max_output_tokens, payload={"note": note, "meeting_date": str(meeting_date), "deal": deal})
    except RunStopped:
        raise
    except Exception as exc:                          # noqa: BLE001  one bad note must not stop the batch
        return Extraction(None, "step_error", [type(exc).__name__], flagged, {}, getattr(client, "backend", "?"))
    return Extraction(res.data, res.failure, list(res.errors), flagged, res.usage, res.backend)
