"""Builds the reporting map of one account from classified contacts.

Given lines come from the directory. Missing lines are inferred from seniority within function and are marked.
Assistants attach to the executive their title names, else to the only executive of the account, else stay unattached.
"""
import re

from .taxonomy import SENIORITY_RANK

EXEC_WORDS = [
    ("general_management", re.compile(r"\bceo\b|managing director|geschäftsführ|geschaeftsführ|geschäftsleitung|director general|direcci[oó]n|direzione|presidencia|vorstand|\bmd\b|amministratore delegato|fundador|founder")),
    ("operations", re.compile(r"\bcoo\b|chief operating|operations|betrieb|operaciones|operativ")),
    ("finance", re.compile(r"\bcfo\b|finance|financ|finanz|finanzielle|financiero|finanziario")),
    ("it", re.compile(r"\bcio\b|\bcto\b")),
]


def _rank(p):
    return SENIORITY_RANK.get(p["cls"]["seniority"], 0)


def _is_top_exec(p):
    return p["cls"]["seniority"] == "c_level" and p["cls"]["function"] in ("general_management", "operations", "finance", "it")


def _break_cycles(parent):
    """Drop one edge from every cycle. An inferred edge goes first. Returns the cycles as lists of contact ids."""
    cycles = []
    for start in sorted(parent):
        seen, cur = [], start
        while cur is not None and parent.get(cur) and parent[cur]["parent"] is not None and cur not in seen:
            seen.append(cur)
            cur = parent[cur]["parent"]
        if cur is not None and cur in seen:
            cycle = seen[seen.index(cur):]
            drop = sorted(cycle, key=lambda c: (parent[c]["kind"] != "inferred", c))[0]
            parent[drop] = {"parent": None, "kind": "dropped", "ambiguous": False, "candidates": 0, "assist": False}
            cycles.append(sorted(cycle))
    return cycles


def _exec_for_assistant(title, people):
    t = title.lower()
    execs = [p for p in people if p["cls"]["role"] != "executive_assistant" and (_is_top_exec(p) or (p["cls"]["function"] == "finance" and p["cls"]["seniority"] in ("director", "vp")))]
    for fn, pat in EXEC_WORDS:
        if pat.search(t):
            pool = sorted([p for p in execs if p["cls"]["function"] == fn], key=lambda p: (-_rank(p), p["contact_id"]))
            if pool:
                return pool[0]["contact_id"], len(pool) > 1 and _rank(pool[0]) == _rank(pool[1])
            return None, False
    tops = [p for p in people if _is_top_exec(p) and p["cls"]["role"] != "executive_assistant"]
    if len(tops) == 1:
        return tops[0]["contact_id"], False
    return None, False


def build_account_map(account_id, people, use_inference=True):
    """`people`: dicts with contact_id, name, title, department, reports_to and cls (function, seniority, role, ...)."""
    ids = {p["contact_id"] for p in people}
    byid = {p["contact_id"]: p for p in people}
    parent, notes, ignored = {}, [], []
    for p in sorted(people, key=lambda p: p["contact_id"]):
        cid, given = p["contact_id"], (p.get("reports_to") or "").strip()
        if given and given == cid:
            ignored.append((cid, "reports to itself"))
            given = ""
        elif given and given not in ids:
            ignored.append((cid, "reports_to points at nobody in the cleaned directory"))
            given = ""
        if given:
            parent[cid] = {"parent": given, "kind": "given", "ambiguous": False, "candidates": 1, "assist": p["cls"]["role"] == "executive_assistant"}
    for p in sorted(people, key=lambda p: p["contact_id"]):
        cid = p["contact_id"]
        if cid in parent or not use_inference:
            continue
        cls = p["cls"]
        if cls["role"] == "executive_assistant":
            target, amb = _exec_for_assistant(p["title"], people)
            if target:
                parent[cid] = {"parent": target, "kind": "inferred", "ambiguous": amb, "candidates": 1, "assist": True}
            continue
        if cls["function"] == "unknown" or cls["role"] == "unclear":
            continue
        peers = [q for q in people if q["contact_id"] != cid and q["cls"]["role"] != "executive_assistant" and q["cls"]["function"] == cls["function"] and _rank(q) > _rank(p)]
        if peers and cls["seniority"] != "c_level":
            low = min(_rank(q) for q in peers)
            near = sorted([q for q in peers if _rank(q) == low], key=lambda q: q["contact_id"])
            parent[cid] = {"parent": near[0]["contact_id"], "kind": "inferred", "ambiguous": len(near) > 1, "candidates": len(near), "assist": False}
            continue
        tops = sorted([q for q in people if q["contact_id"] != cid and q["cls"]["function"] == "general_management" and q["cls"]["seniority"] == "c_level"],
                      key=lambda q: q["contact_id"])
        if not tops and cls["seniority"] != "c_level":
            tops = sorted([q for q in people if q["contact_id"] != cid and _is_top_exec(q) and q["cls"]["function"] == "operations"], key=lambda q: q["contact_id"])
        if tops and not (cls["function"] == "general_management" and cls["seniority"] == "c_level"):
            parent[cid] = {"parent": tops[0]["contact_id"], "kind": "inferred", "ambiguous": len(tops) > 1, "candidates": len(tops), "assist": False}
    cycles = _break_cycles(parent)
    for cyc in cycles:
        notes.append("reporting cycle broken: " + " -> ".join(cyc))
    parent = {c: e for c, e in parent.items() if e["parent"] is not None}
    children = {}
    for cid, e in sorted(parent.items()):
        children.setdefault(e["parent"], []).append(cid)
    assistants = {}
    for cid, e in sorted(parent.items()):
        if e["assist"] and byid[cid]["cls"]["role"] == "executive_assistant":
            assistants.setdefault(e["parent"], []).append(cid)
    roots = sorted(c for c in ids if c not in parent and byid[c]["cls"]["function"] != "unknown" and byid[c]["cls"]["role"] != "unclear"
                   and byid[c]["cls"]["role"] != "executive_assistant")
    unplaced = sorted(c for c in ids if c not in parent and c not in roots)
    return {"account_id": account_id, "nodes": byid, "parent": parent, "children": children, "assistants": assistants, "roots": roots,
            "unplaced": unplaced, "notes": notes, "ignored_given": ignored, "cycles": cycles}


def subtree_size(amap, cid, given_only=False):
    """People beneath `cid` (assistants excluded). With given_only, only given lines count."""
    total, stack, seen = 0, [cid], {cid}
    while stack:
        cur = stack.pop()
        for ch in amap["children"].get(cur, []):
            e = amap["parent"][ch]
            if ch in seen or e["assist"] or (given_only and e["kind"] != "given"):
                continue
            seen.add(ch)
            total += 1
            stack.append(ch)
    return total
