"""Plain text helpers: sentences, normal form for comparison, and numbers written in digits or words.

Protects against: formatting noise being read as a change, and a number in words being missed.
Does not protect against: numbers written in a way not listed here ("a fortnight", "a quarter"). Those are
not read as numbers, and the change falls through to the other rules.
"""
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen".split())}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SCALES = {"hundred": 100, "thousand": 1000}
NUMBER_WORDS = set(UNITS) | set(TENS) | set(SCALES)
MULTIPLIER_WORDS = {"twice": 2.0, "double": 2.0, "triple": 3.0, "thrice": 3.0}

SPELLING = {"license": "licence", "licenses": "licences", "organization": "organisation", "organizational": "organisational",
            "authorized": "authorised", "authorize": "authorise", "e-mail": "email", "whilst": "while", "per cent": "percent",
            "program": "programme", "defense": "defence", "behavior": "behaviour", "recognized": "recognised",
            "minimize": "minimise", "utilize": "utilise", "center": "centre"}

_SENT_SPLIT = re.compile(r"(?<=[.;])\s+(?=[A-Z(])")
_NUMBERING = re.compile(r"^\s*(?:\d+(?:\.\d+)*[.)]?|\([a-z0-9]{1,3}\)|[-*•])\s+")
_WORD_OR_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?|[A-Za-z]+(?:'[A-Za-z]+)?|[%€]")


@lru_cache(maxsize=None)
def _fold(text):
    t = str(text)
    if not t.isascii():
        t = unicodedata.normalize("NFKC", t)
        t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    t = t.replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"')
    t = t.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", t).strip()


def fold(text):
    """NFKC, straight quotes and dashes, no zero-width characters, single spaces."""
    return _fold(str(text))


def strip_numbering(line):
    return _NUMBERING.sub("", line, count=1)


def split_sentences(text):
    text = fold(text)
    return [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()] if text else []


@dataclass
class Quantity:
    value: float
    unit: str            # days hours months years percent times eur_million count
    start: int
    end: int
    conflict: bool = False
    text: str = ""


def _words_value(words):
    """Value of a run of number words, or None when the run makes no sense."""
    total, current, seen = 0, 0, False
    for w in words:
        if w in UNITS:
            current += UNITS[w]
        elif w in TENS:
            current += TENS[w]
        elif w == "hundred":
            current = max(current, 1) * 100
        elif w == "thousand":
            total += max(current, 1) * 1000
            current = 0
        else:
            continue                                   # "and"
        seen = True
    return float(total + current) if seen else None


def _number_spans(text):
    """Every number in `text` as (value, start, end, kind). Digits and words, with 'and a half' handled."""
    low = text.lower()
    toks = [(m.group(0), m.start(), m.end()) for m in _WORD_OR_NUM.finditer(low)]
    out, i = [], 0
    while i < len(toks):
        tok, s, e = toks[i]
        if re.fullmatch(r"\d[\d,]*(?:\.\d+)?", tok):
            try:
                val = float(tok.replace(",", ""))
            except ValueError:
                i += 1
                continue
            out.append([val, s, e, "digits"])
            i += 1
        elif tok in NUMBER_WORDS:
            j, run = i, []
            while j < len(toks):
                t2, s2, e2 = toks[j]
                if t2 in NUMBER_WORDS:
                    run.append(t2)
                elif t2 == "and" and j + 1 < len(toks) and toks[j + 1][0] in NUMBER_WORDS and run and run[-1] in SCALES:
                    run.append(t2)
                else:
                    break
                if j + 1 < len(toks) and low[e2:toks[j + 1][1]].strip(" -") != "":
                    j += 1
                    break
                j += 1
            val = _words_value(run)
            end = toks[j - 1][2]
            if val is not None:
                out.append([val, s, end, "words"])
            i = j
        else:
            i += 1
    merged = []
    for val, s, e, kind in out:                         # "ninety (90)": one number, flagged when the two disagree
        if kind == "digits" and merged and merged[-1][3] == "words" and re.fullmatch(r"\s*\(\s*", low[merged[-1][2]:s]):
            if abs(merged[-1][0] - val) > 1e-9:
                merged[-1].append(True)
            merged[-1][2] = e + (1 if low[e:e + 1] == ")" else 0)
            continue
        merged.append([val, s, e, kind])
    return [(m[0], m[1], m[2], len(m) > 4) for m in merged]


_UNIT_WORDS = [(r"(?:per ?cent|percent|%)", "percent"), (r"(?:calendar |business |working )?days?", "days"), (r"hours?", "hours"),
               (r"months?", "months"), (r"years?", "years"), (r"(?:times|x|fold)", "times"), (r"(?:million|m)\b", "eur_million")]


def quantities(text):
    """Numbers with units from `text`. A clause reference ("clause 4") is not a quantity."""
    text = fold(text)
    low = text.lower()
    found = []
    for val, s, e, conflict in _number_spans(text):
        before = low[max(0, s - 12):s].strip()
        if re.search(r"(?:clause|section|article|schedule)s?$", before):
            continue
        tail = low[e:e + 24]
        half = re.match(r"\s+and a half\b", tail)
        if half:
            val, e = val + 0.5, e + half.end()
            tail = low[e:e + 24]
        cur = re.search(r"(?:eur|€|euros?)\s*$", low[max(0, s - 6):s])
        m = re.match(r"\s*(?:-\s*)?", tail)
        rest = tail[m.end():] if m else tail
        unit = None
        if cur:
            if re.match(r"\s*(?:million|m)\b", tail):
                unit, e = "eur_million", e + re.match(r"\s*(?:million|m)\b", tail).end()
            else:
                unit, val = "eur_million", val / 1_000_000
        else:
            for pat, name in _UNIT_WORDS:
                mm = re.match(pat, rest)
                if mm and name != "eur_million":
                    unit, e = name, e + m.end() + mm.end()
                    break
        found.append(Quantity(val, unit or "count", s, e, conflict, text[s:e]))
    for m in re.finditer(r"\b(twice|double|triple|thrice)\b", low):
        found.append(Quantity(MULTIPLIER_WORDS[m.group(1)], "times", m.start(), m.end(), False, m.group(0)))
    return sorted(found, key=lambda q: q.start)


def _digits_for_words(text):
    """Replace number words, and 'ninety (90)', by digits so equal numbers compare equal."""
    spans = _number_spans(text)
    out, pos = [], 0
    for val, s, e, _ in spans:
        out.append(text[pos:s])
        out.append(f"{val:g}")
        pos = e
    out.append(text[pos:])
    return "".join(out)


def normal_form(sentence, rename=None):
    if not rename:
        return _normal_form(sentence)
    return _normal_form(sentence, tuple(sorted(rename.items())))


@lru_cache(maxsize=None)
def _normal_form(sentence, rename=None):
    """A sentence reduced to what carries meaning: case, spacing, punctuation, numbering, spelling and number style removed.

    A reference to another clause ("clause 4") is kept. The pipeline writes the template's numbers over a renumbered
    contract's references first, so a reference that points somewhere new still shows as a change."""
    t = fold(strip_numbering(sentence))
    for old, new in (rename or ()):
        t = re.sub(rf"\b{re.escape(old)}\b", new, t)
    t = t.lower()
    t = _digits_for_words(t)
    t = re.sub(r"\b(" + "|".join(re.escape(k) for k in sorted(SPELLING, key=len, reverse=True)) + r")\b",
               lambda m: SPELLING[m.group(1)], t)
    t = t.replace("%", " percent").replace("-", " ")
    t = re.sub(r"[^\w\s.]", " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def tokens(text):
    return re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
