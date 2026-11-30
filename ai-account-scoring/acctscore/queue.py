"""File-based review queue: pending -> approved or rejected, with an audit log that is append-only by convention.

Edits change only the brief text. The rubric score runs in shadow mode and is not part of a proposal's CRM fields.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from .checks import run_checks
from .config import ROOT, load_config
from .pipeline import fields_to_write
from .shadow import append_shadow

FOLDERS = ("pending", "approved", "rejected")
EDITABLE = ("headline", "summary", "questions_for_first_call", "signal_to_consider", "missing_facts")
ID_RE = re.compile(r"P-[A-Za-z0-9]+")
MAX_TEXT = 2000


class QueueError(Exception):
    """A review action was refused."""


def valid_id(pid):
    """True only for ids like P-A0106. Path pieces ('../', '/', spaces, newlines) never match."""
    return isinstance(pid, str) and ID_RE.fullmatch(pid) is not None


def content_hash(account_id, fields):
    """SHA-256 over the canonical JSON of the exact fields to be written plus the account id."""
    body = json.dumps({"account_id": account_id, "fields": fields}, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def default_dir(cfg):
    """Queue folder from config, under the project folder."""
    return ROOT / cfg["review"]["queue_folder"]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _path(qdir, status, pid):
    if not valid_id(pid):
        raise QueueError(f"invalid proposal id: {pid!r} (must look like P-A0106)")
    return Path(qdir) / status / f"{pid}.json"


def _load(path):
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise QueueError(f"{path.name} cannot be read: {e}")
    if not isinstance(data, dict):
        raise QueueError(f"{path.name} is not a proposal")
    return data


def _audit(qdir, entry):
    """Append one JSON line. By convention the file is only ever opened for append; nothing enforces it."""
    Path(qdir).mkdir(parents=True, exist_ok=True)
    with open(Path(qdir) / "audit_log.jsonl", "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def audit_entries(qdir):
    """Read the audit log as a list of dicts."""
    p = Path(qdir) / "audit_log.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def find(qdir, pid):
    """Return (status, proposal) or raise QueueError."""
    for st in FOLDERS:
        p = _path(qdir, st, pid)
        if p.exists():
            return st, _load(p)
    raise QueueError(f"no such proposal: {pid}")


def list_items(qdir, status="pending"):
    """Proposal ids in a folder, sorted. Files whose names are not valid ids are ignored."""
    d = Path(qdir) / status
    return sorted(p.stem for p in d.glob("*.json") if valid_id(p.stem)) if d.exists() else []


def _last_recorded_hash(qdir, pid):
    """Content hash on the latest 'submitted' or 'edited' audit line for this proposal."""
    hs = [e.get("content_sha256") for e in audit_entries(qdir) if e.get("proposal_id") == pid and e.get("action") in ("submitted", "edited")]
    return hs[-1] if hs else None


def _require_unchanged(qdir, pid, prop):
    """The pending file must still match what the tool last recorded. Catches hand edits to the file."""
    recorded = _last_recorded_hash(qdir, pid)
    if recorded is None or recorded != content_hash(prop.get("account_id"), prop.get("fields_to_write")):
        raise QueueError(f"{pid}: the pending file does not match the last recorded content; it was changed outside the review tool")


def submit(qdir, proposal, now=None, cfg=None):
    """Put a proposal in pending. Refuses a bad id and a second proposal with the same id (duplicates).

    The queue does not trust what the proposer sent: it re-runs the output checks and rebuilds the CRM
    fields from the brief, and records a hash of those fields in the audit log.
    """
    cfg = cfg or load_config()
    pid = proposal.get("proposal_id")
    for st in FOLDERS:
        if _path(qdir, st, pid).exists():
            raise QueueError(f"duplicate: {pid} already exists in {st}")
    proposal = dict(proposal, status="pending")
    proposal["checks"] = run_checks(proposal.get("brief"), proposal.get("facts"), cfg)
    proposal["fields_to_write"] = fields_to_write(proposal.get("brief"))
    p = _path(qdir, "pending", pid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(proposal, indent=2, sort_keys=True))
    if proposal.get("shadow"):
        append_shadow(qdir, cfg, proposal["shadow"])
    _audit(qdir, {"time": now or _now(), "proposal_id": pid, "action": "submitted", "reviewer": None,
                  "reason": f"checks_passed={proposal['checks']['passed']}", "from": None, "to": "pending",
                  "content_sha256": content_hash(proposal.get("account_id"), proposal["fields_to_write"])})
    return pid


def _check_reviewer(reviewer, cfg):
    if reviewer not in cfg["review"]["reviewers"]:
        raise QueueError(f"{reviewer!r} is not an allowed reviewer")


def _move(qdir, pid, proposal, to, decision):
    proposal = dict(proposal, status=to, decision=decision)
    dest = _path(qdir, to, pid)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(proposal, indent=2, sort_keys=True))
    _path(qdir, "pending", pid).unlink()
    return proposal


def validate_edit(field, value):
    """Refuse a value of the wrong type or size for this brief field. Returns None if fine."""
    def text_ok(x):
        return isinstance(x, str) and 0 < len(x.strip()) and len(x) <= MAX_TEXT
    if field in ("headline", "summary"):
        return None if text_ok(value) else f"{field} must be non-empty text of at most {MAX_TEXT} characters"
    if field == "signal_to_consider":
        return None if value is None or text_ok(value) else "signal_to_consider must be text or null"
    if field == "questions_for_first_call":
        ok = isinstance(value, list) and 2 <= len(value) <= 3 and all(text_ok(x) for x in value)
        return None if ok else "questions_for_first_call must be a list of 2 to 3 non-empty texts"
    if field == "missing_facts":
        ok = isinstance(value, list) and len(value) <= 20 and all(text_ok(x) for x in value)
        return None if ok else "missing_facts must be a list of non-empty texts"
    return f"field {field!r} cannot be edited (only brief text can be edited)"


def edit(qdir, pid, reviewer, field, value, cfg, now=None):
    """Change one brief field, re-run the checks, keep the proposal pending."""
    _check_reviewer(reviewer, cfg)
    problem = validate_edit(field, value)
    if problem:
        raise QueueError(problem)
    st, prop = find(qdir, pid)
    if st != "pending":
        raise QueueError(f"{pid} is {st}, not pending")
    _require_unchanged(qdir, pid, prop)
    old = prop["brief"].get(field)
    prop["brief"][field] = value
    prop["checks"] = run_checks(prop["brief"], prop["facts"], cfg)
    prop["fields_to_write"] = fields_to_write(prop["brief"])
    prop.setdefault("edits", []).append({"by": reviewer, "field": field, "from": old, "to": value})
    _path(qdir, "pending", pid).write_text(json.dumps(prop, indent=2, sort_keys=True))
    _audit(qdir, {"time": now or _now(), "proposal_id": pid, "action": "edited", "reviewer": reviewer,
                  "reason": field, "from": "pending", "to": "pending", "checks_passed_after": prop["checks"]["passed"],
                  "content_sha256": content_hash(prop["account_id"], prop["fields_to_write"])})
    return prop


def approve(qdir, pid, reviewer, cfg, reason="", now=None):
    """Approve a pending proposal.

    Never trusts a stored pass flag: the output checks are run again on the content being approved.
    Refused if they fail, if the pending file differs from what the tool last recorded, or if the
    fields to write do not match the brief. The audit line stores a SHA-256 of the exact fields
    to be written plus the account id; the CRM writer recomputes it.
    """
    _check_reviewer(reviewer, cfg)
    st, prop = find(qdir, pid)
    if st != "pending":
        raise QueueError(f"{pid} is {st}, not pending")
    _require_unchanged(qdir, pid, prop)
    result = run_checks(prop.get("brief"), prop.get("facts"), cfg)
    if not result["passed"]:
        raise QueueError("checks are failing; edit the brief until they pass, or reject")
    fields = fields_to_write(prop["brief"])
    if fields != prop.get("fields_to_write"):
        raise QueueError("the fields to write do not match the brief")
    prop["checks"] = result
    digest = content_hash(prop["account_id"], fields)
    t = now or _now()
    decision = {"action": "approve", "reviewer": reviewer, "time": t, "reason": reason, "content_sha256": digest}
    _move(qdir, pid, prop, "approved", decision)
    _audit(qdir, {"time": t, "proposal_id": pid, "action": "approved", "reviewer": reviewer, "account_id": prop["account_id"],
                  "reason": reason, "from": "pending", "to": "approved", "content_sha256": digest})


def reject(qdir, pid, reviewer, cfg, reason, now=None):
    """Reject a pending proposal. A reason is required and is stored in the audit log. Nothing reads rejections yet (feeding them back into the rubric and prompt is Planned)."""
    _check_reviewer(reviewer, cfg)
    if not reason.strip():
        raise QueueError("a reason is required to reject")
    st, prop = find(qdir, pid)
    if st != "pending":
        raise QueueError(f"{pid} is {st}, not pending")
    t = now or _now()
    _move(qdir, pid, prop, "rejected", {"action": "reject", "reviewer": reviewer, "time": t, "reason": reason})
    _audit(qdir, {"time": t, "proposal_id": pid, "action": "rejected", "reviewer": reviewer,
                  "reason": reason, "from": "pending", "to": "rejected"})
