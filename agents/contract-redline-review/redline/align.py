"""Pair the clauses of a returned contract with the clauses of the template.

Pairing uses the heading and the content, never the number, so a renumbered or moved clause still pairs.

Protects against: renumbering, reordering and heading rewording hiding or inventing a change.
Does not protect against: a clause split in two or two merged into one. The halves show as added or deleted
clauses and go to a person.
"""
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

from .text import normal_form, tokens


@dataclass
class Alignment:
    pairs: list = field(default_factory=list)       # (template index, contract index, score)
    deleted: list = field(default_factory=list)     # template indexes with no partner
    added: list = field(default_factory=list)       # contract indexes with no partner
    renumbered: int = 0
    moved: int = 0


def _head_key(h):
    return re.sub(r"[^a-z ]", "", h.lower()).strip()


@lru_cache(maxsize=None)
def heading_similarity(a, b):
    a, b = _head_key(a), _head_key(b)
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    jac = len(ta & tb) / len(ta | tb)
    return max(SequenceMatcher(None, a, b).ratio(), jac)


def content_similarity(a, b):
    ta, tb = set(tokens(normal_form(a))), set(tokens(normal_form(b)))
    if not ta and not tb:
        return 1.0
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def _tokset(clause):
    return set(tokens(normal_form(clause.text)))


def _jac(ta, tb):
    if not ta and not tb:
        return 1.0
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def score(tc, cc, w_head=0.6, w_body=0.4, ttok=None, ctok=None):
    body = _jac(ttok if ttok is not None else _tokset(tc), ctok if ctok is not None else _tokset(cc))
    return w_head * heading_similarity(tc.heading, cc.heading) + w_body * body


def _longest_increasing(seq):
    """Length of the longest increasing subsequence, and the set of its positions."""
    n = len(seq)
    best, prev = [1] * n, [-1] * n
    for i in range(n):
        for j in range(i):
            if seq[j] < seq[i] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    if not n:
        return set()
    k = max(range(n), key=lambda i: best[i])
    keep = set()
    while k != -1:
        keep.add(k)
        k = prev[k]
    return keep


def align_clauses(template, contract, cfg=None):
    """Greedy one-to-one pairing by descending score. Returns an Alignment."""
    cfg = cfg or {}
    wh, wb, floor = cfg.get("heading_weight", 0.6), cfg.get("content_weight", 0.4), cfg.get("min_score", 0.45)
    tt, ct = [_tokset(t) for t in template], [_tokset(c) for c in contract]
    scored = sorted(((score(t, c, wh, wb, tt[ti], ct[ci]), ti, ci) for ti, t in enumerate(template) for ci, c in enumerate(contract)),
                    key=lambda x: (-x[0], x[1], x[2]))
    used_t, used_c, pairs = set(), set(), []
    for s, ti, ci in scored:
        if s < floor:
            break
        if ti in used_t or ci in used_c:
            continue
        used_t.add(ti)
        used_c.add(ci)
        pairs.append((ti, ci, round(s, 4)))
    pairs.sort()
    al = Alignment(pairs=pairs, deleted=[i for i in range(len(template)) if i not in used_t],
                   added=[i for i in range(len(contract)) if i not in used_c])
    al.renumbered = sum(1 for ti, ci, _ in pairs if str(contract[ci].number) != str(template[ti].number))
    keep = _longest_increasing([ci for _, ci, _ in pairs])
    al.moved = len(pairs) - len(keep)
    return al
