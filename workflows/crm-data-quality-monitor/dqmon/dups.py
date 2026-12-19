"""Duplicate scoring for accounts and contacts. Transparent weighted score, two thresholds, blocking to keep it fast."""
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import combinations

from . import textnorm as tn
from .scan import fid


@lru_cache(maxsize=400000)
def _ratio(a, b):
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def acct_sig(a):
    return (tn.norm_name(a["name"]), tn.norm_domain(a["domain"]), tn.key(a["city"]),
            tn.key(tn.canonical("country", a["country"]) or a["country"]), tn.digits(a["phone"]))


@lru_cache(maxsize=400000)
def acct_components(sa, sb):
    na, da, ca, ka, pa = sa
    nb, db, cb, kb, pb = sb
    return {"name": round(_ratio(na, nb), 4), "domain": 1.0 if da and da == db else 0.0, "city": 1.0 if ca and ca == cb else 0.0,
            "country": 1.0 if ka and ka == kb else 0.0, "phone": 1.0 if len(pa) >= 8 and pa == pb else 0.0}


def combine(weights, comps):
    return round(sum(weights[k] * comps[k] for k in weights), 4)


@lru_cache(maxsize=400000)
def _scored(components_fn, wkey, sa, sb):
    comps = components_fn(sa, sb)
    return combine(dict(wkey), comps), comps


def con_sig(c):
    e = tn.email_clean(c["email"]) if tn.email_ok(c["email"]) else ""
    local, _, dom = e.partition("@")
    return (tn.key(c["name"]), e, local, dom, tn.digits(c["phone"]), c["account_id"].strip())


@lru_cache(maxsize=400000)
def con_components(sa, sb):
    na, ea, la, da, pa, aa = sa
    nb, eb, lb, db, pb, ab = sb
    return {"email": 1.0 if ea and ea == eb else 0.0, "name": round(_ratio(na, nb), 4), "account": 1.0 if aa and aa == ab else 0.0,
            "phone": 1.0 if len(pa) >= 8 and pa == pb else 0.0,
            "email_local": round(_ratio(la, lb), 4) if da and da == db else 0.0}


def _name_blocks(n):
    keys = set()
    for t in n.split():
        if len(t) >= 4:
            keys.update(("t:" + t, "p:" + t[:4], "s:" + t[-4:]))
    return keys


def _pairs_from_blocks(blocks, cap):
    pairs = set()
    for ids in blocks.values():
        if 1 < len(ids) <= cap:
            ids = sorted(set(ids))
            pairs.update(combinations(ids, 2))
    return pairs


def account_pairs(state, cfg, floor=None):
    """Return scored pairs at or above `floor` (default: the possible threshold). Each pair: a, b, score, components."""
    c = cfg["duplicates"]["accounts"]
    floor = c["possible"] if floor is None else floor
    sigs = {i: acct_sig(a) for i, a in state.accounts.items()}
    blocks = {}
    for i, s in sigs.items():
        keys = _name_blocks(s[0])
        if s[1]:
            keys.add("d:" + s[1])
        if len(s[4]) >= 8:
            keys.add("h:" + s[4])
        for k in keys:
            blocks.setdefault(k, []).append(i)
    out = []
    wkey = tuple(sorted(c["weights"].items()))
    for a, b in sorted(_pairs_from_blocks(blocks, 60)):
        sc, comps = _scored(acct_components, wkey, sigs[a], sigs[b])
        if sc >= floor:
            out.append({"a": a, "b": b, "score": sc, "components": comps})
    return out


def contact_pairs(state, cfg, floor=None):
    c = cfg["duplicates"]["contacts"]
    floor = c["possible"] if floor is None else floor
    sigs = {i: con_sig(x) for i, x in state.contacts.items()}
    blocks = {}
    for i, s in sigs.items():
        if s[5]:
            blocks.setdefault("a:" + s[5], []).append(i)
        if s[1]:
            blocks.setdefault("e:" + s[1], []).append(i)
        if len(s[4]) >= 8:
            blocks.setdefault("h:" + s[4], []).append(i)
    out = []
    wkey = tuple(sorted(c["weights"].items()))
    for a, b in sorted(_pairs_from_blocks(blocks, 60)):
        sc, comps = _scored(con_components, wkey, sigs[a], sigs[b])
        if sc >= floor:
            out.append({"a": a, "b": b, "score": sc, "components": comps})
    return out


def name_only_pairs(state, cfg):
    """The naive matcher used for comparison: normalised names alike at or above the name-only threshold."""
    thr = cfg["duplicates"]["name_only_threshold"]
    sigs = {i: acct_sig(a) for i, a in state.accounts.items()}
    blocks = {}
    for i, s in sigs.items():
        for k in _name_blocks(s[0]):
            blocks.setdefault(k, []).append(i)
    out = []
    for a, b in sorted(_pairs_from_blocks(blocks, 80)):
        r = _ratio(sigs[a][0], sigs[b][0])
        if r >= thr:
            out.append({"a": a, "b": b, "score": round(r, 4)})
    return out


def dup_findings(state, cfg, rules, owner):
    """Findings for duplicate pairs, plus the pair list with scores."""
    findings, pairs = [], []
    for obj, fn, key in (("account", account_pairs, "accounts"), ("contact", contact_pairs, "contacts")):
        c = cfg["duplicates"][key]
        pre = "ACC" if obj == "account" else "CON"
        for p in fn(state, cfg):
            tier = "LIKELY" if p["score"] >= c["likely"] else "POSSIBLE"
            rule = f"{pre}-DUP-{tier}"
            rec = f"{p['a']}|{p['b']}"
            comp = ", ".join(f"{k} {v:.2f}" for k, v in p["components"].items())
            findings.append({"finding_id": fid(rule, rec), "rule_id": rule, "object": obj, "record": rec, "score_object": obj + "s_pair",
                             "score_record": rec, "severity": rules[rule]["severity"], "owner": owner,
                             "detail": f"score {p['score']:.2f} ({comp})"})
            pairs.append(dict(p, object=obj, tier=tier.lower(), rule=rule))
    return findings, pairs
