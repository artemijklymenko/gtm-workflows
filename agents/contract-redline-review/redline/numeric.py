"""Numeric rules: read a number from changed text and place it in the playbook's bands.

The result is a floor. The model step can make it stricter and never looser.

Protects against: a longer payment term, a bigger liability cap, a shorter breach notice and similar numeric
asks being waved through, and against numbers written in words.
Does not protect against: a number that the text does not state ("a quarter", "net of one fortnight"), or a
second issue in the same sentence as a recognised number. Those are the eval set's hard cases.
"""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from .playbook import SEVERITY
from .text import normal_form, quantities, tokens

UNLIMITED = re.compile(r"\b(?:unlimited|uncapped|no (?:cap|limit)|without (?:any )?(?:cap|limit)|shall not be limited|not (?:be )?(?:subject to )?(?:a |any )?(?:cap|limit))", re.I)
STANDARD_CAP_PHRASE = re.compile(r"paid or payable for that contract year|annual fees", re.I)


@dataclass
class Finding:
    metric: str
    value: float
    position_id: str | None
    outcome: str
    approver: str | None
    reason: str
    implausible: bool = False
    residual: bool = False


# Words that may change next to a number without the number reading being incomplete.
NUMBER_TOKENS = {"day", "days", "hour", "hours", "month", "months", "year", "years", "percent", "times", "x", "fold", "calendar",
                 "business", "working", "net", "twice", "double", "triple", "thrice"}


def residual_words(before, after):
    """Words that differ between the two sentences once numbers and their units are ignored. Empty when only a figure changed."""
    tb, ta = tokens(normal_form(before or "")), tokens(normal_form(after))
    out = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, tb, ta, autojunk=False).get_opcodes():
        if tag != "equal":
            out += [w for w in tb[i1:i2] + ta[j1:j2] if w not in NUMBER_TOKENS and not re.fullmatch(r"[\d.]+", w)]
    return out


def _first(qs, unit):
    return next((q for q in qs if q.unit == unit), None)


def extract(metric, sentence):
    """(value, quantity or None) for one metric from one sentence, or None when the sentence does not state it."""
    s = sentence.lower()
    qs = quantities(sentence)
    if metric == "payment_days" and re.search(r"pay|invoice|net |due", s):
        q = _first(qs, "days")
        if q:
            return q.value, q
        m = _first(qs, "months")
        return (m.value * 30, m) if m else None
    if metric == "price_notice_days" and re.search(r"increase|price|uplift", s) and "notice" in s:
        q = _first(qs, "days")
        return (q.value, q) if q else None
    if metric == "liability_cap_multiple" and re.search(r"liab|cap\b|limit", s):
        if UNLIMITED.search(sentence):
            return float("inf"), None
        for unit, div in (("times", 1), ("months", 12)):
            q = _first(qs, unit)
            if q and (unit == "times" or re.search(r"fees|charges", s)):
                return q.value / div, q
        q = _first(qs, "percent")
        if q and q.value >= 50:
            return q.value / 100, q
        if STANDARD_CAP_PHRASE.search(sentence):
            return 1.0, None
        return None
    if metric == "breach_notice_hours" and "breach" in s:
        q = _first(qs, "hours")
        if q:
            return q.value, q
        d = _first(qs, "days")
        return (d.value * 24, d) if d else None
    if metric == "sla_credit_pct" and "credit" in s:
        q = next((x for x in qs if x.unit == "percent" and x.value < 90), None)
        return (q.value, q) if q else None
    if metric == "uptime_pct" and re.search(r"availab|uptime", s):
        q = next((x for x in qs if x.unit == "percent" and 90 <= x.value <= 100), None)
        return (q.value, q) if q else None
    if metric == "audit_notice_days" and re.search(r"audit|notice", s):
        q = _first(qs, "days")
        return (q.value, q) if q else None
    if metric == "insurance_eur_m" and re.search(r"insur|cover", s):
        q = _first(qs, "eur_million")
        return (q.value, q) if q else None
    return None


def _plausible(metric, value, cfg):
    n = cfg.get("numbers", {})
    if value == float("inf"):
        return True
    if value <= 0:
        return False
    limit = {"payment_days": n.get("max_days", 730), "price_notice_days": n.get("max_days", 730), "audit_notice_days": n.get("max_days", 730),
             "breach_notice_hours": n.get("max_hours", 720), "liability_cap_multiple": n.get("max_multiple", 20),
             "sla_credit_pct": n.get("max_percent", 100), "uptime_pct": n.get("max_percent", 100),
             "insurance_eur_m": n.get("max_eur_million", 1000)}[metric]
    return value <= limit


def place(spec, value, playbook, clause_id, deal, text):
    """The band for `value`: (position, outcome, approver, note)."""
    for band in spec["bands"]:
        if "within" not in band:
            hit = True
        elif spec["more_demanding"] == "higher":
            hit = value <= band["within"] + 1e-9
        else:
            hit = value >= band["within"] - 1e-9
        if hit:
            pos = playbook.position(clause_id, band["position"])
            outcome, approver, note = playbook.resolve(pos, deal, text)
            return pos, outcome, approver, note
    raise AssertionError("a validated playbook always has a last band")


def findings(playbook, clause_id, sentence, deal, cfg=None, before=None):
    """Numeric findings for one changed sentence in one clause. Empty when no metric of the clause is stated.

    `before` is the template sentence ("" for an added sentence, None when unknown). A number inside the standard or a
    fallback band only settles the change when the figure is all that changed. Any other new or removed word
    makes the reading incomplete, and the finding becomes "cannot tell", which goes to Legal.
    """
    cfg = cfg or {}
    clause = playbook.clause(clause_id)
    out = []
    for spec in (clause or {}).get("numeric", []):
        got = extract(spec["metric"], sentence)
        if got is None:
            continue
        value, q = got
        if q is not None and q.conflict:
            out.append(Finding(spec["metric"], value, None, "needs_approval", "Legal",
                               "The number in words and the number in digits disagree.", True))
            continue
        if not _plausible(spec["metric"], value, cfg):
            out.append(Finding(spec["metric"], value, None, "needs_approval", "Legal",
                               f"The {spec['metric'].replace('_', ' ')} of {value:g} is outside any plausible range.", True))
            continue
        if value == float("inf"):
            pos = playbook.position(clause_id, "cap_unlimited")
            out.append(Finding(spec["metric"], value, pos["id"], pos["outcome"], pos["approver"], "No limit on liability.", False))
            continue
        pos, outcome, approver, note = place(spec, value, playbook, clause_id, deal, sentence)
        if before is not None and SEVERITY[outcome] < SEVERITY["cannot_tell"]:
            extra = residual_words(before, sentence)
            if extra:
                out.append(Finding(spec["metric"], value, None, "cannot_tell", "Legal",
                                   f"The number reads as {pos['description'].rstrip('.').lower()}, but the sentence changed in other ways too. Sent to Legal.",
                                   False, True))
                continue
        shown = f"{value:g}"
        out.append(Finding(spec["metric"], value, pos["id"], outcome, approver,
                           f"Read {shown} {spec['unit'].replace('_', ' ')}: {pos['description']}" + (f" {note}" if note else ""), False))
    return out


def strictest(items):
    """The most severe finding, first one on a tie. None for an empty list."""
    best = None
    for f in items:
        if best is None or SEVERITY[f.outcome] > SEVERITY[best.outcome]:
            best = f
    return best
