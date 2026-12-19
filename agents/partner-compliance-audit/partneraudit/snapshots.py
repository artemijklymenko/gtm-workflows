"""Reads one month of page snapshots (one JSON line per page) and the diff against last month.

A bad line is quarantined with a reason and the rest of the month goes on. A missing month file is reported to the
caller, which skips that month and diffs the next one against the last good snapshot.

Does not protect against: a snapshot that is complete and wrong. A real fetch would add robots rules, rate limits and
pages that fail to load, and each of those needs a failed-fetch state per page that this build does not model.
"""
import json
from pathlib import Path

from .textutil import fingerprint, split_passages

MAX_TEXT = 20000


class MonthMissing(Exception):
    """The snapshot file for a month is not there."""


def load_month(path):
    """Return (pages, quarantine, duplicates). pages maps (partner_id, page) to {'lang', 'text'}."""
    p = Path(path)
    if not p.is_file():
        raise MonthMissing(f"snapshot file missing: {p.name}")
    pages, quarantine, dupes = {}, [], 0
    for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            quarantine.append({"file": p.name, "line": n, "reason": "line is not valid JSON"})
            continue
        if not isinstance(rec, dict) or not all(isinstance(rec.get(k), str) and rec.get(k).strip() for k in ("p", "page", "text")):
            quarantine.append({"file": p.name, "line": n, "reason": "missing partner, page or text"})
            continue
        if len(rec["text"]) > MAX_TEXT:
            quarantine.append({"file": p.name, "line": n, "reason": f"page text longer than {MAX_TEXT} characters"})
            continue
        key = (rec["p"], rec["page"])
        if key in pages:
            dupes += 1
        pages[key] = {"lang": rec.get("lang") if rec.get("lang") in ("en", "it", "de", "es") else "en", "text": rec["text"]}
    return pages, quarantine, dupes


def diff_page(cur_text, prev_text):
    """Classify each passage of the current page against the previous version.

    Returns (passages, change). passages is a list of (text, status, fingerprint) with status unchanged, trivial or
    audit. trivial means only a date or whitespace differs. change is new, changed, trivial_only or unchanged.
    """
    cur = split_passages(cur_text)
    if prev_text is None:
        return [(t, "audit", fingerprint(t)) for t in cur], "new"
    prev = split_passages(prev_text)
    prev_raw = set(prev)
    prev_fp = {fingerprint(t) for t in prev}
    out = []
    for t in cur:
        fp = fingerprint(t)
        out.append((t, "unchanged" if t in prev_raw else "trivial" if fp in prev_fp else "audit", fp))
    if set(cur) == prev_raw:
        return out, "unchanged"
    removed = prev_fp - {fp for _, _, fp in out}
    return out, ("changed" if removed or any(s == "audit" for _, s, _ in out) else "trivial_only")
