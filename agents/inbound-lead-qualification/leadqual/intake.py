"""Step 1: read the form file, validate each line, clean the text, drop retries and link repeats.

Every line ends in exactly one place: an accepted lead, a logged duplicate or a quarantine row with a reason.
Nothing here raises on bad data. A missing file is the only error, and it names the file.
"""
import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from agentkit.guard import clean_text, redact_contact_details
from .injection import find_instruction_like

from .common import as_date, fold

EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[A-Za-z]{2,}$")
TEXT_FIELDS = ("name", "company", "job_title", "country", "team_size_band", "message")


class IntakeError(Exception):
    """The input file cannot be read at all."""


def lead_key(email, message):
    """Same person, same words: the same key, however many times the form is sent."""
    body = f"{str(email).strip().lower()}|{fold(message)}"
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def _text(value, limit):
    """Returns (clean text, was it cut)."""
    raw = "" if value is None else str(value)
    cleaned = clean_text(raw, None)
    return (cleaned[:limit].rstrip(), True) if len(cleaned) > limit else (cleaned, False)


def validate(raw, cfg, line_no):
    """One decoded line to (lead, None) or (None, reason). The lead has `flags` for every gap found."""
    ic = cfg["intake"]
    if not isinstance(raw, dict):
        return None, "line is JSON but not an object"
    email = raw.get("email")
    if not isinstance(email, str) or not email.strip():
        return None, "email is missing"
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        return None, "email is not a valid address"
    stamp = raw.get("submitted_at")
    try:
        when = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None, "submitted_at is missing or not a timestamp"
    if when.date() > as_date(cfg["as_of"]):
        return None, "submitted_at is after the as-of date"
    for field in TEXT_FIELDS:
        v = raw.get(field)
        if v is not None and not isinstance(v, str):
            return None, f"{field} is not text"
    flags, hits = [], []
    out = {}
    for field in TEXT_FIELDS:
        limit = ic["max_message_chars"] if field == "message" else ic["max_field_chars"]
        out[field], cut = _text(raw.get(field), limit)
        if cut:
            flags.append(f"{field}_truncated")
        hits += [{"field": field, "phrase": p} for p in find_instruction_like(raw.get(field) or "")]
    if not out["message"] and not out["company"]:
        return None, "no message and no company: nothing to answer"
    if not out["message"]:
        flags.append("no_message")
    for field in ("name", "company", "job_title"):
        if not out[field]:
            flags.append(f"{field}_blank")
    if out["country"] and out["country"] not in ic["countries"]:
        flags.append("country_unknown")
    if not out["country"]:
        flags.append("country_blank")
    band = out["team_size_band"]
    if band and band not in ic["team_size_bands"]:
        flags.append("band_invalid")
        out["team_size_band"] = band = ""
    if not band:
        flags.append("band_blank")
    sid = raw.get("submission_id")
    sid = clean_text(sid, 40) if isinstance(sid, str) and sid.strip() else ""
    key = lead_key(email, out["message"])
    if not sid:
        sid, _ = f"NOID-{key[:8]}", flags.append("submission_id_missing")
    free = set(ic["free_email_domains"])
    domain = email.rsplit("@", 1)[1]
    out.update(submission_id=sid, lead_key=key, email=email, domain=domain, personal_email=domain in free, submitted_at=when, flags=flags,
               injection_hits=hits, line_no=line_no, repeat_of=None)
    return out, None


def read_leads(path, cfg):
    """Returns (accepted leads in time order, duplicates, quarantine rows). Raises IntakeError for a missing file."""
    p = Path(path)
    if not p.is_file():
        raise IntakeError(f"leads file not found: {p}")
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise IntakeError(f"leads file cannot be read: {p.name} ({type(exc).__name__})")
    parsed, quarantine = [], []

    def reject(line_no, sid, reason, raw_text):
        quarantine.append({"line_no": line_no, "submission_id": sid, "reason": reason, "excerpt": redact_contact_details(clean_text(raw_text, 80))})

    for n, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except ValueError:
            reject(n, "", "line is not valid JSON", line)
            continue
        lead, reason = validate(raw, cfg, n)
        if reason:
            reject(n, clean_text(raw.get("submission_id"), 40) if isinstance(raw, dict) else "", reason, line)
        else:
            parsed.append(lead)
    parsed.sort(key=lambda x: (x["submitted_at"], x["line_no"]))
    accepted, duplicates = [], []
    seen_keys, seen_ids, last_by_email = {}, {}, {}
    window = timedelta(days=cfg["intake"]["repeat_window_days"])
    for lead in parsed:
        first = seen_keys.get(lead["lead_key"])
        if first is not None:
            duplicates.append({"submission_id": lead["submission_id"], "duplicate_of": first, "lead_key": lead["lead_key"], "submitted_at": lead["submitted_at"].isoformat(timespec="seconds"),
                               "reason": "same lead key: the same person sent the same words again"})
            continue
        if lead["submission_id"] in seen_ids:                              # the id is reused for different content: keep both
            lead["flags"].append("submission_id_reused")
            lead["submission_id"] = f"{lead['submission_id']}#{seen_ids[lead['submission_id']] + 1}"
        seen_ids[lead["submission_id"].split("#")[0]] = seen_ids.get(lead["submission_id"].split("#")[0], 0) + 1
        prev = last_by_email.get(lead["email"])
        if prev is not None and lead["submitted_at"] - prev["submitted_at"] <= window:
            lead["repeat_of"] = prev["repeat_of"] or prev["submission_id"]
            lead["flags"].append("repeat")
        seen_keys[lead["lead_key"]] = lead["submission_id"]
        last_by_email[lead["email"]] = lead
        accepted.append(lead)
    return accepted, duplicates, quarantine
