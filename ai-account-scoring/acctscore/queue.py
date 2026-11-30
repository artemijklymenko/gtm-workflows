"""File-based review queue: pending -> approved or rejected, with an append-only audit log.

Edits change only the brief text. The rubric score runs in shadow mode and is not part of a proposal's CRM fields.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from .checks import run_checks
from .config import ROOT
from .config import load_config
from .pipeline import fields_to_write
from .shadow import append_shadow

FOLDERS = ("pending", "approved", "rejected")
EDITABLE = ("headline", "summary", "questions_for_first_call", "signal_to_consider", "missing_facts")


class QueueError(Exception):
    """A review action was refused."""


def default_dir(cfg):
    """Queue folder from config, under the project folder."""
    return ROOT / cfg["review"]["queue_folder"]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _path(qdir, status, pid):
    return Path(qdir) / status / f"{pid}.json"


def _audit(qdir, entry):
    """Append one JSON line. The file is only ever opened for append."""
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
            return st, json.loads(p.read_text())
    raise QueueError(f"no such proposal: {pid}")


def list_items(qdir, status="pending"):
    """Proposal ids in a folder, sorted."""
    d = Path(qdir) / status
    return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []


def submit(qdir, proposal, now=None, cfg=None):
    """Put a proposal in pending. Refuses a second proposal for the same account (duplicates)."""
    pid = proposal["proposal_id"]
    for st in FOLDERS:
        if _path(qdir, st, pid).exists():
            raise QueueError(f"duplicate: {pid} already exists in {st}")
    proposal = dict(proposal, status="pending")
    p = _path(qdir, "pending", pid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(proposal, indent=2, sort_keys=True))
    if proposal.get("shadow"):
        append_shadow(qdir, cfg or load_config(), proposal["shadow"])
    _audit(qdir, {"time": now or _now(), "proposal_id": pid, "action": "submitted", "reviewer": None,
                  "reason": f"checks_passed={proposal['checks']['passed']}", "from": None, "to": "pending"})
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


def edit(qdir, pid, reviewer, field, value, cfg, now=None):
    """Change one brief field, re-run the checks, keep the proposal pending."""
    _check_reviewer(reviewer, cfg)
    if field not in EDITABLE:
        raise QueueError(f"field {field!r} cannot be edited (only brief text can be edited)")
    st, prop = find(qdir, pid)
    if st != "pending":
        raise QueueError(f"{pid} is {st}, not pending")
    old = prop["brief"].get(field)
    prop["brief"][field] = value
    prop["checks"] = run_checks(prop["brief"], prop["facts"], cfg)
    prop["fields_to_write"] = fields_to_write(prop["brief"])
    prop.setdefault("edits", []).append({"by": reviewer, "field": field, "from": old, "to": value})
    _path(qdir, "pending", pid).write_text(json.dumps(prop, indent=2, sort_keys=True))
    _audit(qdir, {"time": now or _now(), "proposal_id": pid, "action": "edited", "reviewer": reviewer,
                  "reason": field, "from": "pending", "to": "pending", "checks_passed_after": prop["checks"]["passed"]})
    return prop


def approve(qdir, pid, reviewer, cfg, reason="", now=None):
    """Approve a pending proposal. Refused if its checks fail: edit it until they pass, or reject it."""
    _check_reviewer(reviewer, cfg)
    st, prop = find(qdir, pid)
    if st != "pending":
        raise QueueError(f"{pid} is {st}, not pending")
    if not prop["checks"]["passed"]:
        raise QueueError("checks are failing; edit the brief until they pass, or reject")
    t = now or _now()
    decision = {"action": "approve", "reviewer": reviewer, "time": t, "reason": reason}
    _move(qdir, pid, prop, "approved", decision)
    _audit(qdir, {"time": t, "proposal_id": pid, "action": "approved", "reviewer": reviewer,
                  "reason": reason, "from": "pending", "to": "approved"})


def reject(qdir, pid, reviewer, cfg, reason, now=None):
    """Reject a pending proposal. A reason is required: it feeds back into the rubric and prompt."""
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
