"""Small text helpers: dates, amounts, passages, fingerprints, sentence quotes.

Does not protect against: dates written in words in other languages, or amounts with unusual separators.
Those are reported as unreadable by the callers, never guessed.
"""
import hashlib
import re
import unicodedata
from datetime import date

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12, "dez": 12, "dic": 12, "gen": 1, "mag": 5, "giu": 6, "lug": 7, "ago": 8, "set": 9, "ott": 10,
          "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
          "september": 9, "october": 10, "november": 11, "december": 12,
          "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8,
          "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
          "januar": 1, "februar": 2, "märz": 3, "mai": 5, "juni": 6, "juli": 7, "oktober": 10, "dezember": 12,
          "enero": 1, "febrero": 2, "abril": 4, "junio": 6, "julio": 7, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
_MONTH_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
NUM_DATE_RE = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b")
WORD_DATE_RE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\.?\s+(?:de\s+)?({_MONTH_NAMES})\.?\s+(?:de\s+)?(\d{{4}})\b", re.IGNORECASE)
US_DATE_RE = re.compile(rf"\b({_MONTH_NAMES})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.IGNORECASE)
ANY_DATE_RE = re.compile("|".join(f"(?:{r.pattern})" for r in (ISO_RE, NUM_DATE_RE, WORD_DATE_RE, US_DATE_RE)), re.IGNORECASE)


def find_dates(text):
    """Every readable date in `text`, as (date, matched text), in order. Invalid dates are skipped."""
    found = []
    for m in ANY_DATE_RE.finditer(text or ""):
        s = m.group(0)
        d = parse_date(s)
        if d:
            found.append((d, s, m.start()))
    return found


def parse_date(s):
    s = (s or "").strip()
    try:
        m = ISO_RE.fullmatch(s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = NUM_DATE_RE.fullmatch(s)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))      # day first, as in the applicants' countries
        m = WORD_DATE_RE.fullmatch(s)
        if m:
            return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        m = US_DATE_RE.fullmatch(s)
        if m:
            return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    except ValueError:
        return None
    return None


def months_between(earlier, later):
    """Whole calendar months from `earlier` to `later` (later minus earlier), counting a part month as not complete."""
    n = (later.year - earlier.year) * 12 + later.month - earlier.month
    return n - (1 if later.day < earlier.day else 0)


# ---- amounts -----------------------------------------------------------------------------------------------------

_NUM = r"\d{1,3}(?:[\u00a0\u202f ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*"
_SUF = "millions|million|millón|millones|milioni|milione|mio|mln|mn|m|thousands|thousand|tausend|tsd|mila|mil|k"
AMOUNT_RE = re.compile(rf"(?:(?:EUR|€)\s?({_NUM})(?:\s?({_SUF})\b)?|({_NUM})(?:\s?({_SUF})\b)?\s?(?:EUR|€))", re.IGNORECASE)


def parse_number(s):
    """'1.5' 1.5, '2,000,000' 2000000, '2.000.000' 2000000, '750.000' 750000, '24,00' 24.0, '2 000 000' 2000000."""
    s = re.sub(r"[   ]", "", s)
    if not s:
        return None
    dots, commas = s.count("."), s.count(",")
    if dots and commas:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        s = s.replace(thou, "").replace(dec, ".")
    elif dots or commas:
        sep = "." if dots else ","
        n = dots or commas
        tail = s.rsplit(sep, 1)[1]
        if n > 1 or (len(tail) == 3 and len(s.split(sep)[0]) <= 3 and s.split(sep)[0] != "0"):
            s = s.replace(sep, "")
        else:
            s = s.replace(sep, ".")
    try:
        return float(s)
    except ValueError:
        return None


def find_amounts(text):
    """Every EUR amount in `text`, as (value, matched text, start offset). A million or k suffix is applied."""
    out = []
    for m in AMOUNT_RE.finditer(text or ""):
        num = m.group(1) or m.group(3)
        suf = (m.group(2) or m.group(4) or "").lower()
        val = parse_number(num)
        if val is None:
            continue
        if suf in ("m", "mn", "mio", "mln") or suf.startswith(("million", "milion", "millon", "millón")):
            val *= 1_000_000
        elif suf:
            val *= 1_000
        out.append((val, m.group(0), m.start()))
    return out


# ---- names -------------------------------------------------------------------------------------------------------

SUFFIXES = {"srl", "s.r.l", "spa", "s.p.a", "gmbh", "ag", "sl", "s.l", "sa", "s.a", "ltd", "limited", "bv", "b.v", "llc", "inc", "oy", "ab", "sas", "sarl", "kg", "ug", "sp", "zoo", "nv", "lda", "co"}


def entity_key(name):
    """A name reduced to comparable words: lower case, no punctuation, no legal suffix, '&' as 'and'."""
    t = unicodedata.normalize("NFKC", name or "").lower().replace("&", " and ")
    t = re.sub(r"[.,;:()'\"]", "", t)
    words = [w for w in re.split(r"\s+", t) if w]
    words = ["and" if w in ("und", "y", "e", "et") else w for w in words]
    while words and words[-1] in {s.replace(".", "") for s in SUFFIXES}:
        words.pop()
    return " ".join(words)


# ---- passages ----------------------------------------------------------------------------------------------------

def split_passages(text):
    """Blocks between blank lines, whitespace-trimmed, empty blocks dropped."""
    return [p.strip() for p in re.split(r"\n\s*\n", (text or "").replace("\r\n", "\n")) if p.strip()]


def norm_for_diff(text):
    """Lower case, dates removed, whitespace collapsed. Two passages with the same result differ only trivially."""
    t = ANY_DATE_RE.sub(" ", unicodedata.normalize("NFKC", text or "")).lower()
    return re.sub(r"\s+", " ", t).strip()


def fingerprint(text):
    return hashlib.sha1(norm_for_diff(text).encode("utf-8")).hexdigest()[:12]


def squash(text):
    """Case and whitespace folded text for 'contains this statement' checks."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text or "")).strip().casefold()


_SENT_RE = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-ÖØ-Þ\"'\[0-9])")


def sentences(text):
    """Sentences of a passage, original characters kept, so each is an exact substring of the passage."""
    return [s for s in _SENT_RE.split(text or "") if s.strip()]


def sentence_at(text, pos):
    """The sentence of `text` that contains offset `pos`, as an exact substring."""
    start = 0
    for s in sentences(text):
        i = text.find(s, start)
        if i <= pos < i + len(s):
            return s
        start = i + len(s)
    return (text or "")[:200]
