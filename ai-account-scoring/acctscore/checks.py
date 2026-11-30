"""Automatic checks on a brief: schema, facts-only, limits, banned content."""
import re
from .model_interface import facts_block

REQUIRED = ["headline", "summary", "why_this_tier", "questions_for_first_call", "signal_to_consider", "missing_facts"]
TEXT_FIELDS = ["headline", "summary", "why_this_tier", "questions_for_first_call", "signal_to_consider"]
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*")


def texts(brief):
    """All free-text strings in the brief that a reader will see."""
    out = []
    for k in TEXT_FIELDS:
        v = brief.get(k)
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            out.extend(x for x in v if isinstance(x, str))
    return out


def check_schema(brief, cfg):
    """Required fields present, right types and list sizes."""
    f, lim = [], cfg["brief_limits"]
    for k in REQUIRED:
        if k not in brief:
            f.append(f"missing field: {k}")
    if f:
        return f
    for k in ("headline", "summary"):
        if not isinstance(brief[k], str) or not brief[k].strip():
            f.append(f"{k} must be a non-empty string")
    for k, lo, hi in (("why_this_tier", 1, 3), ("questions_for_first_call", 2, 3)):
        v = brief[k]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            f.append(f"{k} must be a list of strings")
        elif not lo <= len(v) <= hi:
            f.append(f"{k} must have {lo} to {hi} items, has {len(v)}")
    if brief["signal_to_consider"] is not None and not isinstance(brief["signal_to_consider"], str):
        f.append("signal_to_consider must be a string or null")
    if not isinstance(brief["missing_facts"], list):
        f.append("missing_facts must be a list")
    if isinstance(brief["headline"], str) and len(brief["headline"].split()) > lim["max_headline_words"]:
        f.append(f"headline longer than {lim['max_headline_words']} words")
    return f


def _numbers(text):
    return {n.replace(",", "").rstrip(".") for n in NUMBER.findall(text)}


def check_facts_only(brief, facts, cfg):
    """Every number and every capitalised name in the brief must appear in the facts.

    Limits: a name at the very start of a sentence is only checked if the next word is
    also capitalised. A fact stated in different words (a paraphrase) is not detected.
    """
    blob = facts_block(facts)
    ok_numbers = _numbers(blob)
    ok_words = {w.lower() for w in WORD.findall(blob)}
    ok_words |= {p.lower() for w in WORD.findall(blob) for p in w.split("-")}
    ok_words |= {w.lower() for w in cfg["brief_limits"]["allowed_words"]}
    f = []
    for t in texts(brief):
        for n in sorted(_numbers(t) - ok_numbers):
            f.append(f"number not in facts: {n}")
        for sentence in re.split(r"(?<=[.!?:])\s+", t):
            toks = sentence.split()
            for i, tok in enumerate(toks):
                m = WORD.match(tok.strip("(\"'"))
                if not m or not m.group(0)[0].isupper() or len(m.group(0)) == 1:
                    continue
                word = m.group(0)
                if i == 0:
                    nxt = WORD.match(toks[1].strip("(\"'")) if len(toks) > 1 else None
                    if not (nxt and nxt.group(0)[0].isupper()):
                        continue
                low = word.lower()
                if low not in ok_words and not all(p.lower() in ok_words for p in word.split("-")):
                    f.append(f"name not in facts: {word}")
    return sorted(set(f))


def check_limits(brief, cfg):
    """Word count, sentence count, hype words, exclamation marks."""
    lim, f = cfg["brief_limits"], []
    alltext = " ".join(texts(brief))
    words = len(alltext.split())
    if words > lim["max_words"]:
        f.append(f"too long: {words} words (max {lim['max_words']})")
    if words < lim["min_words"]:
        f.append(f"too short: {words} words (min {lim['min_words']})")
    if isinstance(brief.get("summary"), str):
        n = len([s for s in re.split(r"[.!?]+\s*", brief["summary"]) if s.strip()])
        if n > lim["max_sentences"]:
            f.append(f"summary has {n} sentences (max {lim['max_sentences']})")
    for w in lim["hype_words"]:
        if re.search(rf"\b{re.escape(w)}\b", alltext, re.I):
            f.append(f"hype word: {w}")
    if "!" in alltext:
        f.append("exclamation mark")
    return f


def check_banned(brief, cfg):
    """Contact details, news, competitor and financial claims."""
    f = []
    alltext = " ".join(texts(brief))
    for group, pats in cfg["brief_limits"]["banned_patterns"].items():
        for p in pats:
            m = re.search(p, alltext, re.I)
            if m:
                f.append(f"banned content ({group}): '{m.group(0).strip()}'")
    return f


def run_checks(brief, facts, cfg):
    """Run all checks. Returns {passed, failures:[{check, detail}]}. Never raises on a bad brief."""
    failures = []
    schema = check_schema(brief, cfg)
    failures += [{"check": "schema", "detail": d} for d in schema]
    if not schema:
        failures += [{"check": "facts_only", "detail": d} for d in check_facts_only(brief, facts, cfg)]
        failures += [{"check": "limits", "detail": d} for d in check_limits(brief, cfg)]
        failures += [{"check": "banned", "detail": d} for d in check_banned(brief, cfg)]
    return {"passed": not failures, "failures": failures}
