"""The `answer` model step: schema, prompt text, the input the model sees, and the rules baseline.

The baseline is extractive. It picks the best-matching sentences from the top current passages and cites each one.
It is the best simple rule set a careful person would write in an afternoon. It cannot read dates, compare two
documents or reason about a tier, which is what the model step is for.
"""
import re
from pathlib import Path

from agentkit.guard import FENCE_NOTE, fence

from .config import BUILD
from .textutil import sentences, tokens

ANSWER_SCHEMA = {
    "type": "object", "required": ["status", "applies_to", "sentences"], "additionalProperties": False,
    "properties": {
        "status": {"type": "string", "enum": ["answered", "not_in_documents"]},
        "applies_to": {"type": "string", "maxLength": 300},
        "sentences": {"type": "array", "maxItems": 8, "items": {
            "type": "object", "required": ["text", "cite", "quote"], "additionalProperties": False,
            "properties": {"text": {"type": "string", "minLength": 1, "maxLength": 400},
                           "cite": {"type": "string", "maxLength": 120},
                           "quote": {"type": "string", "maxLength": 400}}}},
        "note": {"type": "string", "maxLength": 300},
    },
}
TIERS = ("Team", "Business", "Enterprise")
SKIP_LINES = re.compile(r"^(Capability|Available on|Guide|Segments):")


def system_prompt():
    return (Path(BUILD) / "prompts" / "answer.txt").read_text(encoding="utf-8").strip() + "\n\n" + FENCE_NOTE


def passage_header(p):
    status = f"superseded by {p['superseded_by']}" if p["status"] == "superseded" else "current"
    return f"id: {p['id']} | status: {status} | version {p['version']} | effective {p['effective_date']} | heading: {p['heading']}"


def build_user(question, passages):
    """The fenced question and passages. Newlines inside a passage become ' | ' so the fence keeps its structure."""
    parts = [fence("question", question, 400)]
    for p in passages:
        parts.append(fence("passage", passage_header(p) + " | text: " + p["text"].replace("\n", " | "), 2500))
    return "\n\n".join(parts)


def _tiers_in(text):
    return [t for t in TIERS if re.search(rf"\b{t}\b", text)]


def baseline_answer(payload):
    cfg = payload["baseline"]
    weights, q_terms = payload["weights"], sorted(set(payload["terms"]))
    usable = [p for p in payload["passages"] if (p["status"] == "current" or not cfg.get("skip_superseded", True)) and p["how"] != "pinned"][:3]
    decline = {"status": "not_in_documents", "applies_to": "not applicable", "sentences": []}
    if not q_terms or not usable or payload.get("top_score", 0.0) < cfg["min_top_score"]:
        return decline
    total = sum(weights[t] for t in q_terms) or 1.0
    union = set()
    for p in usable:
        union |= set(tokens(p["text"]) + tokens(p["heading"]) + tokens(p["doc_title"]))
    coverage = sum(weights[t] for t in q_terms if t in union) / total
    if coverage < cfg["min_term_coverage"]:
        return decline
    scored = []
    for rank, p in enumerate(usable):
        head = set(tokens(p["heading"]))
        for pos, s in enumerate(sentences(p["text"])):
            if SKIP_LINES.match(s):
                continue
            toks = set(tokens(s))
            hits = [t for t in q_terms if t in toks]
            if len(hits) < cfg["min_sentence_overlap"]:
                continue
            score = sum(weights[t] for t in hits) + 0.5 * sum(weights[t] for t in q_terms if t in head)
            scored.append((score, rank, pos, p, s))
    if not scored:
        return decline
    best = max(x[0] for x in scored)
    keep = sorted([x for x in scored if x[0] >= 0.5 * best], key=lambda x: (-x[0], x[1], x[2]))[:cfg["max_sentences"]]
    keep.sort(key=lambda x: (x[1], x[2]))
    out = [{"text": s.rstrip(), "cite": p["id"], "quote": s.rstrip()} for _, _, _, p, s in keep]
    tiers = []
    for t in _tiers_in(" ".join(x["text"] for x in out)):
        tiers.append(t)
    first = keep[0][3]
    where = f"document {first['doc_id']} version {first['version']}, effective {first['effective_date']}"
    applies = (f"tiers named in the answer: {', '.join(tiers)}; {where}" if tiers else f"tier not stated in the cited text; {where}")
    if payload.get("pricing"):
        pin = next((p for p in payload["passages"] if p["id"] == payload["policy_passage"]), None)
        line = payload["standard_line"]
        if pin and not any(x["text"] == line for x in out):
            out.append({"text": line, "cite": pin["id"], "quote": line})
    return {"status": "answered", "applies_to": applies, "sentences": out}
