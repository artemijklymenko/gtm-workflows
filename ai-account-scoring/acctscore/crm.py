"""CRM writer. STAND-IN: writes to a local JSON file, not a real CRM.

It accepts only a proposal id and reads only from the approved folder. It then checks that
the file says approved, has a decision from an allowed reviewer, and has a matching
'approved' line in the audit log. Pending and rejected proposals cannot pass.
"""
import json
from pathlib import Path
from .queue import audit_entries, _path, QueueError


class NotApproved(Exception):
    """The proposal is not approved, so it cannot be written."""


def write_approved(qdir, pid, crm_path, cfg, now=None):
    """Write one approved proposal's fields to the stand-in CRM file. Raises NotApproved otherwise."""
    p = _path(qdir, "approved", pid)
    if not p.exists():
        raise NotApproved(f"{pid} is not in the approved folder")
    prop = json.loads(p.read_text())
    dec = prop.get("decision") or {}
    if prop.get("status") != "approved" or dec.get("action") != "approve":
        raise NotApproved(f"{pid} file does not say approved")
    if dec.get("reviewer") not in cfg["review"]["reviewers"]:
        raise NotApproved(f"{pid} approver is not an allowed reviewer")
    if not any(e["proposal_id"] == pid and e["action"] == "approved" and e["reviewer"] == dec["reviewer"]
               for e in audit_entries(qdir)):
        raise NotApproved(f"{pid} has no matching 'approved' line in the audit log")
    crm_path = Path(crm_path)
    crm = json.loads(crm_path.read_text()) if crm_path.exists() else {}
    record = dict(prop["fields_to_write"], written_from=pid, approved_by=dec["reviewer"],
                  approved_at=dec["time"], _standin="local JSON file, not a real CRM")
    crm[prop["account_id"]] = record
    crm_path.parent.mkdir(parents=True, exist_ok=True)
    crm_path.write_text(json.dumps(crm, indent=2, sort_keys=True))
    return record
