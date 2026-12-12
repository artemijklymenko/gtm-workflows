"""Intake: read an export, check each row, merge duplicates, drop internal staff.

Every input row ends in exactly one place: a kept registrant, a merged duplicate, a dropped internal row, or a reject with a reason.
"""
import csv
import datetime as dt
import re
from pathlib import Path

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")
PLACEHOLDER_COMPANIES = {"", "n a", "none", "freelance", "own company", "self employed"}   # compared after normalisation
REQUIRED = ["reg_id", "webinar_id", "email", "name", "company", "job_title", "registered_at", "attended", "minutes_watched"]


class InputError(Exception):
    """A whole input file cannot be used. The message says which file and why."""


def read_rows(path, required=REQUIRED):
    path = Path(path)
    if not path.exists():
        raise InputError(f"input file missing: {path.name}")
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        if not header:
            raise InputError(f"input file is empty or has no header: {path.name}")
        miss = [c for c in required if c not in header]
        if miss:
            raise InputError(f"input file {path.name} lacks columns: {', '.join(miss)}")
        rows = [dict(r) for r in reader]
    return rows


def normalise_email(e):
    e = (e or "").strip().lower()
    if "@" in e:
        local, dom = e.split("@", 1)
        local = local.split("+", 1)[0]
        return f"{local}@{dom}"
    return e


def domain_of(e):
    return e.split("@", 1)[1] if "@" in e else ""


def domain_kind(domain, cfg):
    if domain in cfg["internal_domains"]:
        return "internal"
    if domain in cfg["personal_domains"]:
        return "personal"
    if domain in cfg["academic_domains"]:
        return "academic"
    return "business"


def norm_text(s):
    return re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split()


def validate_row(r, webinar, cfg):
    """Return a reason code, or None when the row is usable."""
    email = (r.get("email") or "").strip()
    if not email:
        return "email_missing"
    if not EMAIL_RE.match(email) or "@@" in email:
        return "email_malformed"
    if r.get("webinar_id") != webinar["webinar_id"]:
        return "webinar_mismatch"
    try:
        dt.datetime.strptime(r.get("registered_at", ""), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return "registered_at_malformed"
    if r.get("attended") not in ("yes", "no"):
        return "attended_value_unknown"
    try:
        minutes = int(r.get("minutes_watched", ""))
    except ValueError:
        return "minutes_out_of_range"
    if minutes < 0 or minutes > int(webinar["duration_minutes"]) + cfg["intake"]["max_extra_minutes"]:
        return "minutes_out_of_range"
    if r["attended"] == "no" and minutes > 0:
        return "attended_inconsistent"
    return None


def overlay_late(initial, late):
    """The later reconciliation replaces rows with the same reg_id and adds new ones. Returns the combined row list."""
    by = {r["reg_id"]: r for r in initial}
    order = [r["reg_id"] for r in initial]
    for r in late:
        if r["reg_id"] not in by:
            order.append(r["reg_id"])
        by[r["reg_id"]] = r
    return [by[k] for k in order]


def _company_key(s):
    t = " ".join(norm_text(s))
    return "" if t in PLACEHOLDER_COMPANIES else t


def _name_key(s):
    return " ".join(norm_text(s))


def _row_to_reg(r):
    return {"person_key": "", "email": normalise_email(r["email"]), "emails": [normalise_email(r["email"])], "name": r["name"].strip(), "company": r["company"].strip(),
            "job_title": r["job_title"].strip(), "registered_at": r["registered_at"], "attended": r["attended"] == "yes", "minutes": int(r["minutes_watched"]),
            "poll_current_tool": r["poll_current_tool"], "poll_replacing": r["poll_replacing"], "poll_timeline": r["poll_timeline"],
            "question": r["question"].strip(), "reg_ids": [r["reg_id"]], "merge_notes": []}


def _better(a, b):
    """The registration that carries the attendance data wins. Ties go to the earlier registration, then the lower reg_id."""
    ka = (a["attended"], a["minutes"], bool(a["question"]))
    kb = (b["attended"], b["minutes"], bool(b["question"]))
    if ka != kb:
        return ka > kb
    return (a["registered_at"], a["reg_ids"][0]) <= (b["registered_at"], b["reg_ids"][0])


def _merge(a, b, note):
    win, lose = (a, b) if _better(a, b) else (b, a)
    out = dict(win)
    for k in ("company", "job_title", "question"):
        if not out[k] and lose[k]:
            out[k] = lose[k]
    out["emails"] = sorted(set(a["emails"]) | set(b["emails"]))
    out["reg_ids"] = sorted(a["reg_ids"] + b["reg_ids"])
    out["registered_at"] = min(a["registered_at"], b["registered_at"])
    out["merge_notes"] = a["merge_notes"] + b["merge_notes"] + [note]
    return out


def intake(rows, webinar, cfg):
    """rows: raw export rows. Returns dict with registrants, rejects, internal, merges, counts."""
    rejects, internal, good = [], [], []
    for r in rows:
        reason = validate_row(r, webinar, cfg)
        if reason:
            rejects.append({"reg_id": r.get("reg_id", ""), "webinar_id": webinar["webinar_id"], "reason_code": reason, "email": r.get("email", ""), "detail": f"minutes={r.get('minutes_watched','')} attended={r.get('attended','')}"})
            continue
        reg = _row_to_reg(r)
        if domain_kind(domain_of(reg["email"]), cfg) == "internal":
            internal.append({"reg_id": r["reg_id"], "webinar_id": webinar["webinar_id"], "email": reg["email"]})
            continue
        good.append(reg)
    # step 1: the same normalised email
    by_email, order = {}, []
    merges = []
    for g in sorted(good, key=lambda x: (x["registered_at"], x["reg_ids"][0])):
        e = g["email"]
        if e in by_email:
            merged = _merge(by_email[e], g, "same_email")
            merges.append({"webinar_id": webinar["webinar_id"], "kind": "same_email", "kept": merged["reg_ids"][0], "reg_ids": ";".join(merged["reg_ids"])})
            by_email[e] = merged
        else:
            by_email[e] = g
            order.append(e)
    regs = [by_email[e] for e in order]
    # step 2: two emails, one person: same name and same company, and not both attended
    if cfg["intake"]["merge_two_email_duplicates"]:
        groups = {}
        for i, g in enumerate(regs):
            ck = _company_key(g["company"])
            if ck:
                groups.setdefault((_name_key(g["name"]), ck), []).append(i)
        drop = set()
        for key in sorted(groups):
            idx = groups[key]
            if len(idx) < 2:
                continue
            if sum(1 for i in idx if regs[i]["attended"]) > 1:
                continue    # two people who both attended are two people
            cur = regs[idx[0]]
            for i in idx[1:]:
                cur = _merge(cur, regs[i], "two_emails_same_name_company")
                drop.add(i)
            regs[idx[0]] = cur
            merges.append({"webinar_id": webinar["webinar_id"], "kind": "two_emails", "kept": cur["reg_ids"][0], "reg_ids": ";".join(cur["reg_ids"])})
        regs = [g for i, g in enumerate(regs) if i not in drop]
    for g in regs:
        biz = [e for e in g["emails"] if domain_kind(domain_of(e), cfg) == "business"]
        g["email"] = biz[0] if biz else g["emails"][0]
        g["person_key"] = f"{webinar['webinar_id']}|{g['email']}"
    regs.sort(key=lambda g: g["person_key"])
    return {"registrants": regs, "rejects": rejects, "internal": internal, "merges": merges,
            "counts": {"rows_in": len(rows), "kept_rows": len(good), "rejected": len(rejects), "internal": len(internal), "registrants": len(regs)}}
