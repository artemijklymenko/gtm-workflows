"""Automatic checks on a brief: schema, facts-only, numbers by field, limits, banned content, markup, language.

What these checks are for: they catch crude failures and reduce reviewer load. They do NOT make a brief
trustworthy. They are pattern checks. A fact reworded so its meaning changes, news written in plain words,
a lowercase invented person, an indirect competitor claim, empty filler, unsupported praise and a
contradiction all pass (see eval/red_team_briefs.yaml, which pins what is and is not caught). The human
approval step is the control.

run_checks never raises: a bad or hostile output becomes a list of failures.
"""
import re

from .model_interface import facts_block

REQUIRED = ["headline", "summary", "questions_for_first_call", "signal_to_consider", "missing_facts"]
ALLOWED_KEYS = set(REQUIRED) | {"_meta"}
TEXT_FIELDS = ["headline", "summary", "questions_for_first_call", "signal_to_consider", "missing_facts"]
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*")

# Which fact field a number claims, when the text puts the number right before a noun for it.
# Order matters: field workers are matched before employees so "120 field employees" is not read as employees.
CLAIMS = [
    ("field_workers", r"field (?:workers?|staff|technicians?|employees?|engineers?)|technicians?"),
    ("number_of_sites", r"sites?|depots?|locations?|branch(?:es)?|stores?|warehouses?|offices?"),
    ("employees", r"employees?|staff|people|headcount"),
]
NUMBER_WORDS = re.compile(
    r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundreds?|thousands?|millions?|dozens?)\b", re.I)
STOPWORDS = set("""the a an and or of to in on at by for with from is are was were be been it its this that these those they their
has have had not no as but if so than then there here who what how when where which you your we our can will would should
do does did about into over under per each any some all more most also only""".split())
MARKUP = [r"<[A-Za-z/!][^>]*>", r"\*\*|__\w|\w__", r"`", r"\]\(", r"^\s*#{1,6}\s", r"^\s*[-*+]\s", r"^\s*\d+[.)]\s"]


def texts(brief):
    """All free-text strings in the brief that a reader will see. Safe on any input."""
    out = []
    if not isinstance(brief, dict):
        return out
    for k in TEXT_FIELDS:
        v = brief.get(k)
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            out.extend(x for x in v if isinstance(x, str))
    return out


def check_schema(brief, cfg):
    """Required fields present, no unknown keys, right types and list sizes."""
    if not isinstance(brief, dict):
        return [f"output is not a JSON object (got {type(brief).__name__})"]
    f, lim = [], cfg["brief_limits"]
    for k in REQUIRED:
        if k not in brief:
            f.append(f"missing field: {k}")
    for k in sorted(set(map(str, brief)) - ALLOWED_KEYS):
        f.append(f"unknown field: {k}")
    if any(x.startswith("missing field") for x in f):
        return f
    for k in ("headline", "summary"):
        if not isinstance(brief[k], str) or not brief[k].strip():
            f.append(f"{k} must be a non-empty string")
    v = brief["questions_for_first_call"]
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        f.append("questions_for_first_call must be a list of strings")
    elif not 2 <= len(v) <= 3:
        f.append(f"questions_for_first_call must have 2 to 3 items, has {len(v)}")
    if brief["signal_to_consider"] is not None and not isinstance(brief["signal_to_consider"], str):
        f.append("signal_to_consider must be a string or null")
    if not isinstance(brief["missing_facts"], list) or not all(isinstance(x, str) for x in brief["missing_facts"]):
        f.append("missing_facts must be a list of strings")
    if isinstance(brief["headline"], str) and len(brief["headline"].split()) > lim["max_headline_words"]:
        f.append(f"headline longer than {lim['max_headline_words']} words")
    return f


def _numbers(text):
    return {n.replace(",", "").rstrip(".") for n in NUMBER.findall(text)}


def _fact_numbers(facts):
    """Numbers a brief may use freely: those in the account's own values. Not the id, the date or the account notes
    (notes are rule text such as 'fewer than 20 field workers'; a number that appears only there is not an account fact)."""
    ok = set()
    for k, v in facts.items():
        if k in ("account_id", "facts_as_of", "account_notes"):
            continue
        for item in (v if isinstance(v, list) else [v]):
            ok |= _numbers(str(item))
    return ok


def check_facts_only(brief, facts, cfg):
    """Names must be in the facts; numbers must be in the facts, and must match the field they claim.

    Numbers: where a number sits right before a noun for a field ("300 employees", "4 sites", "120 field workers")
    it must equal that field's value. Any other number must appear in an account value (not only in the date,
    the id or the account notes). Number words ("two hundred") are flagged, because they cannot be checked.
    Limits: a name at the very start of a sentence is only checked when the next word is capitalised; a
    lowercase name is not seen; a fact stated in other words is not detected; a claim written as "headcount
    of 300" (number after the noun) is only checked against the general number list.
    """
    blob = facts_block(facts)
    ok_numbers = _fact_numbers(facts)
    ok_words = {w.lower() for w in WORD.findall(blob)}
    ok_words |= {p.lower() for w in WORD.findall(blob) for p in w.split("-")}
    ok_words |= {w.lower() for w in cfg["brief_limits"]["allowed_words"]}
    asof = str(facts.get("facts_as_of", ""))
    f = []
    for t in texts(brief):
        t_nodate = t.replace(asof, " ") if asof else t
        claimed = set()
        for field, nouns in CLAIMS:
            for m in re.finditer(rf"(?<![\d.,])(\d[\d,]*(?:\.\d+)?)\s+(?:[A-Za-z-]+\s+)?(?:{nouns})\b", t_nodate, re.I):
                if m.start(1) in claimed:
                    continue
                claimed.add(m.start(1))
                n, want = m.group(1).replace(",", "").rstrip("."), facts.get(field)
                if want in (None, "not provided"):
                    f.append(f"number claims {field}, which is not provided: {m.group(0)}")
                elif n != str(want):
                    f.append(f"number does not match its field: '{m.group(0)}' but {field} is {want}")
        for m in NUMBER.finditer(t_nodate):
            if m.start() in claimed:
                continue
            n = m.group(0).replace(",", "").rstrip(".")
            if n not in ok_numbers:
                f.append(f"number not in facts: {n}")
        for w in NUMBER_WORDS.findall(t):
            f.append(f"number written as a word cannot be checked: {w.lower()}")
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
    if isinstance(brief, dict) and isinstance(brief.get("summary"), str):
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
    """Contact details, news, competitor and financial claims, instruction-like text, score words. All text fields."""
    f = []
    alltext = " ".join(texts(brief))
    for group, pats in cfg["brief_limits"]["banned_patterns"].items():
        for p in pats:
            m = re.search(p, alltext, re.I)
            if m:
                f.append(f"banned content ({group}): '{m.group(0).strip()}'")
    return f


def check_markup(brief):
    """HTML tags and markdown (bold, code, links, headings, bullets). A brief is plain text."""
    f = []
    for t in texts(brief):
        for p in MARKUP:
            m = re.search(p, t, re.M)
            if m:
                f.append(f"markup is not allowed: '{m.group(0).strip()[:20]}'")
                break
    return sorted(set(f))


def check_language(brief, cfg):
    """The brief must be English. A rough test: the share of very common English words. Not a language detector."""
    lc = cfg["brief_limits"]["language"]
    words = [w.lower() for w in WORD.findall(" ".join(texts(brief)))]
    if len(words) < lc["min_words_to_check"]:
        return []
    ratio = sum(w in STOPWORDS for w in words) / len(words)
    return [f"does not look like English: common English words are {100 * ratio:.0f}% of the text (min {100 * lc['min_stopword_ratio']:.0f}%)"] \
        if ratio < lc["min_stopword_ratio"] else []


def run_checks(brief, facts, cfg):
    """Run all checks. Returns {passed, failures:[{check, detail}]}. Never raises, whatever the output is."""
    failures = []
    steps = [("schema", lambda: check_schema(brief, cfg))]
    if isinstance(brief, dict):
        steps += [("facts_only", lambda: check_facts_only(brief, facts, cfg)), ("limits", lambda: check_limits(brief, cfg)),
                  ("banned", lambda: check_banned(brief, cfg)), ("markup", lambda: check_markup(brief)),
                  ("language", lambda: check_language(brief, cfg))]
    for name, fn in steps:
        try:
            failures += [{"check": name, "detail": d} for d in fn()]
        except Exception as e:                        # a check must never take the pipeline down
            failures.append({"check": name, "detail": f"check could not run on this output ({type(e).__name__})"})
    return {"passed": not failures, "failures": failures}
