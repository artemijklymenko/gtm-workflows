"""A second, separately written check of the onboarding decisions, used only by the tests.

It reads the same documents with its own small code and decides ready or not ready with a different method: it
looks only at the numbers and dates, and ignores names and signatures. The two are compared on the planted cases.
"""
import re
from datetime import date


def _iso(s):
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    months = "january february march april may june july august september october november december".split()
    m = re.search(r"(\d{1,2}) (" + "|".join(months) + r") (\d{4})", s.lower())
    return date(int(m[3]), months.index(m[2]) + 1, int(m[1])) if m else None


def money_ok(text, minimum=1_000_000):
    line = next((ln for ln in text.splitlines() if ln.lower().startswith("cover")), "")
    if "million" in line.lower():
        return float(re.search(r"([\d.]+)\s*million", line.lower())[1]) * 1e6 >= minimum
    digits = re.search(r"([\d.,]+)", line.split(":", 1)[1])[1]
    value = float(digits.replace(",", "").replace(".", "")) if re.fullmatch(r"\d{1,3}([.,]\d{3})+", digits) else float(digits.replace(",", "."))
    return value >= minimum


def oracle_numeric_problems(docs, as_of):
    """Requirement ids that fail on dates and amounts alone: O1 age, O3 cover and validity, O6 consultant dates."""
    bad = set()
    reg = docs.get("registration")
    if reg is not None:
        issued = _iso(next(ln for ln in reg.splitlines() if ln.startswith("Date of issue")))
        cutoff = date(as_of.year - 1, as_of.month, as_of.day)
        if issued is None or issued < cutoff:
            bad.add("O1")
    ins = docs.get("insurance")
    if ins is None:
        bad.add("O3")
    else:
        to = _iso(next(ln for ln in ins.splitlines() if ln.startswith("Valid to")))
        if not money_ok(ins) or to is None or to < as_of:
            bad.add("O3")
    cons = docs.get("consultants")
    if cons is not None:
        ok = [ln for ln in cons.splitlines() if re.match(r"\d\.", ln) and (_iso(ln.split("valid until")[-1]) or date.min) >= as_of]
        if not ok:
            bad.add("O6")
    return bad
