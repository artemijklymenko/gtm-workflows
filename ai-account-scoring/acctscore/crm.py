"""CRM writer. STAND-IN: writes to a local JSON file, not a real CRM.

This is a workflow control, not a security boundary. The writer takes only a proposal id (which must look
like P-A0106) and reads only the approved folder. It refuses unless ALL of these hold:
  - the file says approved, and the approver is on the reviewer allow-list (checked here, not only in the queue);
  - the audit log has an 'approved' line for this id from an allowed reviewer;
  - the SHA-256 of the file's fields to write plus its account id equals the hash on that audit line;
  - the fields to write are exactly what the brief in the file renders to.
So changing what is written needs BOTH the approved file and a matching audit line to be forged. Anyone with
write access to these folders can still do that. A real deployment would use CRM-side permissions and field
history, with the approval recorded by the CRM itself, not by files.
"""
import json
from pathlib import Path
from .pipeline import fields_to_write
from .queue import audit_entries, _path, content_hash, valid_id, QueueError


class NotApproved(Exception):
    """The proposal is not approved, so it cannot be written."""


def write_approved(qdir, pid, crm_path, cfg, now=None):
    """Write one approved proposal's fields to the stand-in CRM file. Raises NotApproved otherwise."""
    if not valid_id(pid):
        raise NotApproved(f"invalid proposal id: {pid!r}")
    p = _path(qdir, "approved", pid)
    if not p.exists():
        raise NotApproved(f"{pid} is not in the approved folder")
    try:
        prop = json.loads(p.read_text())
    except (OSError, ValueError):
        raise NotApproved(f"{pid} file cannot be read")
    if not isinstance(prop, dict) or not isinstance(prop.get("fields_to_write"), dict):
        raise NotApproved(f"{pid} file is not a proposal")
    dec = prop.get("decision") if isinstance(prop.get("decision"), dict) else {}
    if prop.get("proposal_id") != pid:
        raise NotApproved(f"{pid} file carries a different proposal id")
    if prop.get("status") != "approved" or dec.get("action") != "approve":
        raise NotApproved(f"{pid} file does not say approved")
    if dec.get("reviewer") not in cfg["review"]["reviewers"]:
        raise NotApproved(f"{pid} approver is not an allowed reviewer")
    lines = [e for e in audit_entries(qdir) if e.get("proposal_id") == pid and e.get("action") == "approved"]
    if not lines:
        raise NotApproved(f"{pid} has no matching 'approved' line in the audit log")
    line = lines[-1]
    if line.get("reviewer") not in cfg["review"]["reviewers"] or line.get("reviewer") != dec["reviewer"]:
        raise NotApproved(f"{pid} audit line is not from the approver named in the file, or not an allowed reviewer")
    if line.get("content_sha256") != content_hash(prop.get("account_id"), prop["fields_to_write"]):
        raise NotApproved(f"{pid} content does not match the hash recorded at approval; the file changed after approval")
    if prop["fields_to_write"] != fields_to_write(prop.get("brief")):
        raise NotApproved(f"{pid} fields to write do not match its brief")
    crm_path = Path(crm_path)
    crm = json.loads(crm_path.read_text()) if crm_path.exists() else {}
    record = dict(prop["fields_to_write"], written_from=pid, approved_by=dec["reviewer"],
                  approved_at=dec["time"], _standin="local JSON file, not a real CRM")
    crm[prop["account_id"]] = record
    crm_path.parent.mkdir(parents=True, exist_ok=True)
    crm_path.write_text(json.dumps(crm, indent=2, sort_keys=True))
    return record
