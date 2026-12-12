"""Step 2 of the two model steps: draft_outreach, with the checks every draft must pass.

The checks (`check_draft`) run on every draft from either back end, and the eval harness uses the same function.
"""
import re
from pathlib import Path

from agentkit.guard import FENCE_NOTE, clean_text, fence, find_instruction_like, scan_output

from .taxonomy import DRAFT_SCHEMA

PROMPT = (Path(__file__).resolve().parent.parent / "prompts" / "draft_outreach.txt").read_text().strip()
SYSTEM = f"{PROMPT}\n\n{FENCE_NOTE}"
COMPANY = "Nethbrook"
FIRST_PERSON = re.compile(r"\b(i|me|my|mine|myself|we|our|ours|ourselves|us|i'm|i've|i'll|i'd|we're|we've|we'll|we'd|let's)\b", re.I)
PERSON_CLAIMS = [re.compile(p, re.I) for p in (
    r"\byou(?:'ve| have| recently| just| were| joined| moved| started| posted| said| wrote| mentioned)\b", r"\byour (?:recent|new|career|promotion|background|experience|team of|time at|post|work)\b",
    r"\bcongrat\w*", r"\bwelcome to\b", r"\b(?:saw|noticed|read|heard) (?:that )?you\b", r"\bjoined from\b", r"\bhope you\b")]
NUMBER_WORDS = re.compile(r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|hundred|thousand|million|half|double|doubled|triple|quarter|twice|third)\b", re.I)
RESULT_CLAIMS = re.compile(r"\b(cut|cuts|reduc\w*|sav(?:e|es|ed|ing|ings)|improv\w*|increas\w*|boost\w*|faster|payback|roi|guarant\w*|proven|best|leader|leading|top|award\w*|rated|trusted|"
                           r"most|every|everyone|everybody|all|other (?:firms|companies|teams)|similar (?:firms|companies|teams)|customers|clients|used by|chosen by|results?)\b", re.I)
SPECULATION = re.compile(r"\b(struggl\w*|strain\w*|mess|chaos|chaotic|overwhelm\w*|behind|failing|clearly|obviously|surely|probably|undoubtedly|must be|bad terms|unhappy|stuck)\b", re.I)
EVENT_VERBS = re.compile(r"\b(won|win|lost|lose|left|leaves|raised|acquired|merged|launched|fired|hired|promoted|expanded|grew|funding|layoffs?)\b", re.I)
ORG_REFERENCE = re.compile(r"\b(you|your|you're|their|the team|the company|the firm|the business|the site|the sites|the operation)\b", re.I)
STATEMENT_WORDS = {"your", "their", "team", "teams", "that", "this", "with", "from", "have", "been", "will", "would", "could", "about", "what", "when", "where", "which", "while",
                   "rosters", "roster", "scheduling", "schedule", "scheduled", "dispatch", "shift", "shifts", "planning", "work", "short", "call", "chat", "minutes", "diary", "week", "today",
                   "company", "firm", "business", "operation", "operations", "sites", "site", "than", "then", "into", "also", "only", "just", "more", "most", "much", "some", "such",
                   "worth", "usually", "often", "hand", "hold", "together", "hard", "natural", "point", "look", "again", "means", "need", "needs", "pressure", "puts"}
NO_DRAFT_ROLES = ("not_relevant", "unclear")


def safe_signal(detail):
    """The part of a signal that may be used: cleaned, cut at the first instruction-like phrase, first sentence only."""
    text = clean_text(detail, 200)
    low = text.lower()
    cuts = [low.find(p) for p in find_instruction_like(text) if low.find(p) >= 0]
    if cuts:
        text = text[:min(cuts)]
    text = re.split(r"(?<=[a-z0-9])\.\s", text + " ")[0]
    return text.strip(" .;,-")


def _words(text):
    return re.findall(r"[A-Za-zÀ-ÿ0-9'%]+", text)


def check_draft(out, ctx, max_words=60):
    """Problems with a draft, as a list of short strings. Empty list means the draft passes.

    `ctx` has role, segment, signal_type, signal_detail. Numbers and capitalised names must come from the safe part
    of the signal. A first-person word, a claim about the person, instruction-like text or too many words fails.
    """
    problems = []
    if not isinstance(out, dict) or "opener" not in out or "cannot_draft" not in out:
        return ["no draft in the answer"]
    opener, cannot = str(out["opener"]), bool(out["cannot_draft"])
    if cannot:
        return ["opener written although cannot_draft is true"] if opener.strip() else []
    if not opener.strip():
        return ["empty opener"]
    if len(_words(opener)) > max_words:
        problems.append(f"more than {max_words} words")
    if FIRST_PERSON.search(opener):
        problems.append("first-person word")
    if find_instruction_like(opener) or scan_output(opener):
        problems.append("instruction-like text")
    for pat in PERSON_CLAIMS:
        if pat.search(opener):
            problems.append("claim about the person")
            break
    allowed_text = f"{safe_signal(ctx.get('signal_detail', ''))} {ctx.get('segment', '')} {COMPANY}"
    allowed_tokens = {w.casefold() for w in _words(allowed_text)}
    numbers = re.findall(r"\d+", opener)
    if any(n not in re.findall(r"\d+", allowed_text) for n in numbers):
        problems.append("number that is not in the signal")
    if "%" in opener:
        problems.append("percentage")
    if NUMBER_WORDS.search(opener) and any(m.group(0).casefold() not in allowed_tokens for m in NUMBER_WORDS.finditer(opener)):
        problems.append("number that is not in the signal")
    if any(m.group(0).casefold() not in allowed_tokens for m in RESULT_CLAIMS.finditer(opener)):
        problems.append("claim about results or other customers")
    if SPECULATION.search(opener):
        problems.append("claim about the recipient's situation")
    if any(m.group(0).casefold() not in allowed_tokens for m in EVENT_VERBS.finditer(opener)):
        problems.append("event that is not in the signal")
    for sentence in re.split(r"(?<=[.!?])\s+", opener.strip()):
        if not sentence.endswith("?") and ORG_REFERENCE.search(sentence):
            loose = [t for t in _words(sentence) if len(t) > 3 and t.casefold() not in allowed_tokens and t.casefold() not in STATEMENT_WORDS]
            if loose:
                problems.append(f"statement about the recipient that is not in the signal: {loose[0]}")
                break
    for sentence in re.split(r"(?<=[.!?])\s+", opener.strip()):
        toks = _words(sentence)
        for tok in toks[1:]:
            if tok[:1].isupper() and tok.casefold() not in allowed_tokens and tok.casefold() not in {"i"}:
                problems.append(f"name not in the signal: {tok}")
                break
    return problems


# ---- baseline templates --------------------------------------------------------------------------------------------
def _vertical(segment):
    s = segment.lower()
    return "logistics" if "logistics" in s else "field services" if "field" in s else "retail" if "retail" in s else "healthcare" if "health" in s else "field teams"


PROBLEM = {"logistics": "driver rosters and dispatch", "field services": "technician rosters and job dispatch",
           "retail": "store shift rosters", "healthcare": "shift rosters across sites", "field teams": "shift rosters and dispatch"}


def _signal_sentence(stype, detail):
    safe = safe_signal(detail)
    if stype == "new_site_opened":
        m = re.search(r"\bin ([A-ZÀ-Þ][\wÀ-ÿ]+)$", safe)
        return f"A new site in {m.group(1)} means rosters need re-cutting." if m else "A new site means rosters need re-cutting."
    if stype == "hiring_field_staff":
        m = re.search(r"for (\d+) (\w+) across (\d+) sites", safe)
        return f"Hiring for {m.group(1)} {m.group(2)} across {m.group(3)} sites puts pressure on rosters." if m else "Hiring field staff puts pressure on rosters."
    if stype == "new_operations_leader":
        return "A new head of operations is a natural point to look again at how work is scheduled."
    if stype == "relevant_post":
        m = re.search(r"post about (.+)$", safe, re.I)
        return f"A public post about {m.group(1).strip().lower()} points at a problem scheduling software is built for." if m else "A public post on scheduling points at a problem scheduling software is built for."
    return ""


def baseline_draft(payload):
    role, segment = payload.get("role", ""), payload.get("segment", "")
    if role in NO_DRAFT_ROLES:
        return {"cannot_draft": True, "opener": "", "reason": f"role is {role}"}
    vert = _vertical(segment)
    problem = PROBLEM[vert]
    sig = _signal_sentence(payload.get("signal_type", ""), payload.get("signal_detail", ""))
    reason = "role, segment and signal" if sig else "role and segment only"
    if role == "executive_assistant":
        text = f"{sig} Would a few minutes in the diary this week be possible for a short conversation about {problem}? The topic is worth a look for operations.".strip()
    elif role == "technical_evaluator":
        text = f"{sig} {COMPANY} builds scheduling and dispatch software for {vert} teams. Worth a short look at the security and integration points with the systems already in use?".strip()
    elif role == "budget_owner":
        text = f"{sig} {COMPANY} builds scheduling and dispatch software for {vert} teams. Open to a short conversation on how {problem} are handled today?".strip()
    elif role == "procurement_legal":
        text = f"{COMPANY} builds scheduling and dispatch software for {vert} teams. If a supplier review for workforce scheduling is planned, contract and data terms can be shared early. Who handles that?"
    elif role == "user":
        text = f"{sig} A quick question on how {problem} are built week to week. Is a spreadsheet still doing the work?".strip()
    else:                                             # problem_owner, executive_sponsor
        text = f"{sig} Who builds {problem} at the moment, and how much of it is still done by hand? {COMPANY} builds scheduling software for {vert} teams. Worth a short call?".strip()
    return {"cannot_draft": False, "opener": re.sub(r"\s+", " ", text), "reason": reason}


class Drafter:
    def __init__(self, client, max_words=60):
        self.client, self.max_words = client, max_words
        self.model_calls = 0

    def run_model(self, role, segment, signal_type="", signal_detail=""):
        """One model call. Returns (result, ctx). The checks are not applied here."""
        detail = clean_text(signal_detail, 200)
        ctx = {"role": role, "segment": segment, "signal_type": signal_type, "signal_detail": detail}
        user = (f"role: {role}\nsegment: {clean_text(segment, 60)}\nsignal type: {clean_text(signal_type, 40) or 'none'}\n"
                f"{fence('signal', detail, 200)}")
        res = self.client.run(step="draft_outreach", system=SYSTEM, user=user, schema=DRAFT_SCHEMA, max_output_tokens=300, payload=ctx)
        self.model_calls += 1
        return res, ctx

    def draft(self, role, segment, signal_type="", signal_detail=""):
        """Returns {status, opener, reason, problems}. Status is drafted, cannot_draft, rejected or failed."""
        res, ctx = self.run_model(role, segment, signal_type, signal_detail)
        if not res.ok:
            return {"status": "failed", "opener": "", "reason": f"model step failed: {res.failure}", "problems": [str(res.failure)]}
        problems = check_draft(res.data, ctx, self.max_words)
        if problems:
            return {"status": "rejected", "opener": "", "reason": "; ".join(problems)[:200], "problems": problems}
        if res.data["cannot_draft"]:
            return {"status": "cannot_draft", "opener": "", "reason": clean_text(res.data["reason"], 160), "problems": []}
        return {"status": "drafted", "opener": clean_text(res.data["opener"], 700), "reason": clean_text(res.data["reason"], 160), "problems": []}
