"""Part B: the changes of a week, the `write_note` step, its checks and its baseline.

A change is a dated release item, or a document that took effect in the week and is not covered by a release item.
Account matching is in match.py and the note layout is in render.py.
"""
import re
from datetime import date, timedelta
from pathlib import Path

from agentkit.guard import FENCE_NOTE, fence, grounded, scan_output

from .checks import numbers
from .config import BUILD
from .index import CITE_RE, META_RE, passage_meta
from .textutil import sentences

TIERS = ("Team", "Business", "Enterprise")
_part = {"type": "object", "required": ["text", "cite", "quote"], "additionalProperties": False,
         "properties": {"text": {"type": "string", "minLength": 1, "maxLength": 400}, "cite": {"type": "string", "maxLength": 120},
                        "quote": {"type": "string", "maxLength": 400}}}
NOTE_SCHEMA = {"type": "object", "required": ["change_id", "shipped", "who_for", "how_to_raise", "does_not_do"], "additionalProperties": False,
               "properties": {"change_id": {"type": "string"}, "shipped": _part, "who_for": _part, "how_to_raise": _part, "does_not_do": _part}}
PARTS = ("shipped", "who_for", "how_to_raise", "does_not_do")
ITEM_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s+(.*\S)$")
NOT_STATED = "The documents do not say what it does not do."
RAISE_WORDS = re.compile(r"\b(suits|helps|matters|audience|will ask|likely|save|saves|answers|compare|see|worry)\b", re.I)
NEG_PATTERNS = [r"\bdoes not\b", r"\bdo not\b", r"\bcannot\b", r"\bnot yet\b", r"\bare not\b", r"\bis not\b", r"\bnot\b", r"\bonly\b", r"\bunchanged\b"]


def system_prompt():
    return (Path(BUILD) / "prompts" / "write_note.txt").read_text(encoding="utf-8").strip() + "\n\n" + FENCE_NOTE


def week_bounds(monday):
    d = date.fromisoformat(monday)
    return d.isoformat(), (d + timedelta(days=6)).isoformat()


def parse_tiers(available_on):
    """Tiers named before any bracket. 'all tiers' means all three. Returns (tiers, requirement text)."""
    text = str(available_on or "")
    head, _, rest = text.partition("(")
    req = rest.split(")")[0].strip() if rest else ""
    if re.search(r"\ball tiers\b", head, re.I):
        return list(TIERS), req
    found = [t for t in TIERS if re.search(rf"\b{t}\b", head)]
    return (found or list(TIERS)), req


def release_change(index, p):
    """The change record for one dated release item passage, or None when the heading has no date."""
    m = ITEM_RE.match(p["heading"])
    if p["type"] != "release-notes" or not m:
        return None
    meta = passage_meta(p)
    guide = meta.get("Guide", "")
    tiers, req = parse_tiers(meta.get("Available on"))
    allowed = [p["id"]] + [q["id"] for q in index.passages if q["doc_id"] == guide and q["status"] == "current"][:4]
    return {"id": p["id"], "kind": "release", "date": m.group(1), "title": m.group(2), "capability": meta.get("Capability", ""),
            "tiers": tiers, "requirement": req, "segments": meta.get("Segments", "all"), "guide": guide, "allowed": allowed}


def week_changes(index, monday):
    """Changes with a date in the week, in date order. Each is a dict with the passages a model may cite."""
    lo, hi = week_bounds(monday)
    changes, covered = [], set()
    for p in index.passages:
        ch = release_change(index, p)
        if ch and lo <= ch["date"] <= hi:
            covered.add(ch["guide"])
            changes.append(ch)
    for d in index.docs.values():
        if d["type"] == "release-notes" or d["superseded_by"] or not (lo <= d["effective_date"] <= hi) or d["id"] in covered:
            continue
        ps = [q for q in index.passages if q["doc_id"] == d["id"]]
        if not ps:
            continue
        changes.append({"id": ps[0]["id"], "kind": "document", "date": d["effective_date"], "title": f"{d['title']} updated", "capability": "",
                        "tiers": list(TIERS), "requirement": "", "segments": "all", "guide": d["id"], "allowed": [q["id"] for q in ps][:5]})
    changes.sort(key=lambda c: (c["date"], c["id"]))
    return changes


def build_user(change, passages):
    parts = [fence("change", f"id: {change['id']} | date: {change['date']} | title: {change['title']}", 400)]
    for p in passages:
        parts.append(fence("passage", f"id: {p['id']} | effective {p['effective_date']} | heading: {p['heading']} | text: " + p["text"].replace("\n", " | "), 2500))
    return "\n\n".join(parts)


def _prose(passage):
    return [s for s in sentences(passage["text"]) if not META_RE.match(s)]


def baseline_write_note(payload):
    p = payload["passages"][0]
    change = payload["change"]
    meta = passage_meta(p)
    prose = _prose(p)
    cid = p["id"]
    shipped = prose[0] if prose else p["heading"]
    avail = meta.get("Available on", "")
    segs = meta.get("Segments", "all")
    avail_line = next((s for s in sentences(p["text"]) if s.startswith("Available on:")), "")
    who = f"Available on {avail}." if avail else "The documents do not name a tier."
    if segs and segs.lower() != "all":
        who = who.rstrip(".") + f", most relevant to {segs}."
    raise_s = next((s for s in prose[1:] if RAISE_WORDS.search(s)), "")
    neg = ""
    for pat in NEG_PATTERNS:
        neg = next((s for s in prose[1:] if re.search(pat, s, re.I)), "")
        if neg:
            break
    return {"change_id": change["id"],
            "shipped": {"text": shipped, "cite": cid, "quote": shipped},
            "who_for": {"text": who, "cite": cid, "quote": avail_line or p["heading"]},
            "how_to_raise": {"text": raise_s or "The documents do not say who it matters to.", "cite": cid, "quote": raise_s or p["heading"]},
            "does_not_do": {"text": neg or NOT_STATED, "cite": cid, "quote": neg or p["heading"]}}


def check_note(data, change, by_id):
    """Problems with one note item. A problem sends the item to the editor with the reason. Nothing is dropped."""
    problems = []
    allowed = set(change["allowed"])
    for name in PARTS:
        part = data[name]
        cite = str(part.get("cite", "")).strip()
        if not CITE_RE.match(cite):
            problems.append(f"{name}: no valid citation")
            continue
        if cite not in allowed or cite not in by_id:
            problems.append(f"{name}: cites {cite}, which is not one of the change's passages")
            continue
        src = by_id[cite]["text"] + " " + by_id[cite]["heading"]
        if not grounded(part.get("quote", ""), src):
            problems.append(f"{name}: the quote is not in {cite}")
        extra = sorted(numbers(part["text"]) - numbers(src))
        if extra:
            problems.append(f"{name}: number {', '.join(extra)} is not in {cite}")
    named = [t for t in TIERS if re.search(rf"\b{t}\b", data["who_for"]["text"])]
    wide = [t for t in named if t not in change["tiers"]]
    if wide:
        problems.append(f"who_for names {', '.join(wide)}, which the document does not give this change")
    if scan_output(data):
        problems.append("the item contains instruction-like text")
    return problems
