"""Sentence-level comparison of one aligned clause pair, with cosmetic edits set aside and counted.

A change is {kind: modified | added | deleted, before, after}. Cosmetic edits are never changes. They are counted
by kind so the review page can say how many were set aside.

Protects against: spacing, case, punctuation, numbering, spelling variants, number style ("thirty (30)"), a
consistent defined-term rename and a one-word typo fix raising an alarm.
Does not protect against: a harmless reword. It is a change and goes on to be judged. A one-word edit that
looks like a typo and is not one (for example a plural) passes as cosmetic. The eval set has such a case.
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .text import SPELLING, fold, normal_form, tokens

RISK_WORDS = {"not", "no", "never", "all", "any", "each", "every", "only", "sole", "shall", "may", "must", "will", "unlimited",
              "without", "except", "unless", "either", "neither", "both", "customer", "supplier", "party", "parties", "less",
              "more", "than", "after", "before", "within", "least", "most"}
_CAPWORD = re.compile(r"\b[A-Z][a-z]{2,}\b")


@dataclass
class Change:
    kind: str
    before: str
    after: str
    clause_id: str = ""
    heading: str = ""


@dataclass
class ClauseDiff:
    changes: list = field(default_factory=list)
    cosmetic: Counter = field(default_factory=Counter)


def detect_renames(pair_sentences, min_support=3):
    """Find defined-term renames that the contract applies in at least `min_support` sentences.

    `pair_sentences` is a list of (template sentences, contract sentences) per aligned clause. Returns {new: old}.
    """
    votes = Counter()
    for ts, cs in pair_sentences:
        if len(ts) != len(cs):
            continue
        for a, b in zip(ts, cs):
            ta, tb = fold(a).split(), fold(b).split()
            if len(ta) != len(tb):
                continue
            diff = [(x, y) for x, y in zip(ta, tb) if x != y]
            if len(diff) != 1:
                continue
            x = re.sub(r"[^A-Za-z]", "", diff[0][0])
            y = re.sub(r"[^A-Za-z]", "", diff[0][1])
            if _CAPWORD.fullmatch(x) and _CAPWORD.fullmatch(y) and x.lower() != y.lower():
                votes[(x, y)] += 1
    template_words = {w for ts, _ in pair_sentences for s in ts for w in re.findall(r"[A-Za-z]+", s)}
    out = {}
    for (x, y), n in votes.most_common():
        if n >= min_support and y not in template_words and y not in out:
            out[y] = x
    return out


def _is_typo(ka, kb, min_ratio):
    """True when the two normal forms differ in one or two words that look like misspellings of each other."""
    wa, wb = ka.split(), kb.split()
    sm = SequenceMatcher(None, wa, wb, autojunk=False)
    blocks = [op for op in sm.get_opcodes() if op[0] != "equal"]
    if not blocks or len(blocks) > 2:
        return False
    for tag, i1, i2, j1, j2 in blocks:
        if tag != "replace" or i2 - i1 != 1 or j2 - j1 != 1:
            return False
        a, b = wa[i1], wb[j1]
        if len(a) < 4 or len(b) < 4 or re.search(r"\d", a + b) or a in RISK_WORDS or b in RISK_WORDS:
            return False
        if SequenceMatcher(None, a, b).ratio() < min_ratio:
            return False
    return True


def _equal_kind(raw_t, raw_c, key_plain, key_ren):
    if key_plain != key_ren:
        return "rename"
    low = {w for w in re.findall(r"[a-z\-]+", (raw_t + " " + raw_c).lower())}
    if any(k in low for k in SPELLING) and any(v in low for v in SPELLING.values()) or \
            any(k in low and v not in low for k, v in SPELLING.items()):
        if fold(raw_t).lower() != fold(raw_c).lower():
            return "spelling"
    if re.sub(r"[^a-z0-9 ]", "", raw_t.lower()) != re.sub(r"[^a-z0-9 ]", "", raw_c.lower()):
        return "number_style"
    return "format"


def diff_clause(tclause, cclause, rename=None, min_typo_ratio=0.8, clause_id=""):
    """Compare two clauses sentence by sentence. Returns a ClauseDiff."""
    ts, cs = tclause.sentences, cclause.sentences
    kt = [normal_form(s) for s in ts]
    kc_plain = [normal_form(s) for s in cs]
    kc = [normal_form(s, rename) for s in cs]
    out = ClauseDiff()
    sm = SequenceMatcher(None, kt, kc, autojunk=False)
    deleted, added = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                if fold(ts[i]) != fold(cs[j]):
                    out.cosmetic[_equal_kind(ts[i], cs[j], kc_plain[j], kc[j])] += 1
            continue
        t_idx, c_idx = list(range(i1, i2)), list(range(j1, j2))
        paired = set()
        if tag == "replace":
            if len(t_idx) == len(c_idx):                            # same number each side: pair them in order
                pairs = list(zip(t_idx, c_idx))
            else:                                                  # otherwise pair by similarity, above 0.5 only
                pairs = []
                for i in t_idx:
                    best, bj = 0.0, None
                    for j in c_idx:
                        r = SequenceMatcher(None, kt[i], kc[j]).ratio() if j not in paired else 0.0
                        if r > best:
                            best, bj = r, j
                    if bj is not None and best >= 0.5:
                        paired.add(bj)
                        pairs.append((i, bj))
                    else:
                        deleted.append(i)
            for i, j in pairs:
                paired.add(j)
                if _is_typo(kt[i], kc[j], min_typo_ratio):
                    out.cosmetic["typo"] += 1
                else:
                    out.changes.append(Change("modified", ts[i], cs[j], clause_id, tclause.heading))
            added.extend(j for j in c_idx if j not in paired)
        elif tag == "delete":
            deleted.extend(t_idx)
        else:
            added.extend(c_idx)
    moved_t = {i for i in deleted if any(kt[i] == kc[j] for j in added)}
    moved_c = {j for j in added if any(kt[i] == kc[j] for i in deleted)}
    for _ in moved_t:
        out.cosmetic["moved_sentence"] += 1
    for i in deleted:
        if i not in moved_t:
            out.changes.append(Change("deleted", ts[i], "", clause_id, tclause.heading))
    for j in added:
        if j not in moved_c:
            out.changes.append(Change("added", "", cs[j], clause_id, tclause.heading))
    return out
