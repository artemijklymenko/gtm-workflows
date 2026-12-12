"""A file-based approval queue: one JSON file per proposal.

States: pending -> approved -> executed. A pending proposal can also be rejected. A pending or approved
proposal that is not executed in time becomes expired. Nothing moves backward.

    q = ApprovalQueue("queue_dir", audit_log, clock, policy={"auto": ["add_note"], "expiry_days": 7})
    p = q.propose(action, target, payload, reason, evidence, proposed_by, risk)
    q.approve(p["id"], by="rev_ops_lead", note="")      # or reject(...), or edit_and_approve(...)
    q.execute(p["id"], writer)                          # writer(proposal) does the write

`execute` runs the write only if the proposal is approved, not expired, not already executed, and its
fingerprint (sha256 of action, target and payload) still matches the one recorded at approval. It also checks that
the audit log has an approval event for that exact fingerprint and that the audit chain verifies.

The fingerprint covers action, target and payload only. Who proposed it, the risk, the reason, the evidence and the
expiry are not in it. The audit log is what holds the proposer and the proposal time: `approve` refuses a person the
log shows as the proposer, and `execute` refuses a proposal older than the policy allows from the log's time, so a
file edited to change either is still refused. Ids are never reused while the file exists; if a proposal file is
deleted its id can be handed out again, and the audit log then shows two lives for one id.

Several processes may propose at once on a POSIX system: `propose` takes a lock on the queue folder for the id
allocation and the write. Without `fcntl` the queue is for one process at a time.

Protects against: executing something no one approved, executing something edited after approval, executing twice,
acting on a stale approval, approving your own proposal (unless the policy allows it).
Does NOT protect against: a person who can edit these files AND the audit log and recompute the hash chain. This
is a workflow control, not a security boundary. Anyone who can edit the files can approve. A real system keeps
approvals in the CRM or an identity-backed tool. The writer should be safe to run twice, keyed on the proposal id:
a crash between the write and the status change cannot be undone here.
"""
import contextlib
import hashlib
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

try:
    import fcntl
except ImportError:                                  # not a POSIX system: proposing is then for one process at a time
    fcntl = None

from .audit import verify as verify_audit
from .model import canonical, scrub

ID_RE = re.compile(r"P-\d{4,}")
STATUSES = ("pending", "approved", "rejected", "executed", "expired")
RISKS = ("low", "medium", "high")
REQUIRED = ("id", "status", "action", "target", "payload", "proposed_by", "created_at", "expires_at", "fingerprint")
DEFAULT_POLICY = {"auto": [], "allow_self_approval": False, "expiry_days": 7}
APPROVAL_EVENTS = ("approved", "edited_and_approved", "auto_approved")


class ApprovalError(Exception):
    """A transition was refused. The message says which rule refused it."""


def fingerprint(action, target, payload):
    """sha256 over the canonical JSON of action, target and payload."""
    body = canonical({"action": action, "target": target, "payload": payload})
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def valid_id(pid):
    """True only for ids like P-0001. Path pieces ('../', '/', spaces) never match."""
    return isinstance(pid, str) and ID_RE.fullmatch(pid) is not None


class ApprovalQueue:
    def __init__(self, queue_dir, audit, clock, policy=None):
        self.dir = Path(queue_dir)
        self.audit = audit
        self.clock = clock
        self.policy = {**DEFAULT_POLICY, **(policy or {})}

    # ---- files ------------------------------------------------------------------------------------------------

    def _path(self, pid):
        if not valid_id(pid):
            raise ApprovalError(f"invalid proposal id: {pid!r} (must look like P-0001)")
        return self.dir / f"{pid}.json"

    def _read(self, pid):
        path = self._path(pid)
        if not path.is_file():
            raise ApprovalError(f"no such proposal: {pid}")
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError) as e:
            raise ApprovalError(f"{path.name} cannot be read as JSON: {type(e).__name__}")
        if not isinstance(data, dict) or any(k not in data for k in REQUIRED):
            raise ApprovalError(f"{path.name} is not a valid proposal file")
        if data["status"] not in STATUSES or data["id"] != pid:
            raise ApprovalError(f"{path.name} has an unknown status or the wrong id")
        return data

    def _write(self, proposal):
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self._path(proposal["id"])
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(proposal, sort_keys=True, indent=2, ensure_ascii=True) + "\n")
        os.replace(tmp, path)

    @contextlib.contextmanager
    def _lock(self):
        """Hold an exclusive lock on the queue folder (POSIX). The folder itself is locked, so no file is created."""
        self.dir.mkdir(parents=True, exist_ok=True)
        if fcntl is None:
            yield
            return
        fd = os.open(self.dir, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _proposed_entry(self, pid):
        """The last 'proposed' entry the audit log holds for this id, or None."""
        found = None
        for e in self.audit.entries():
            if e.get("event") == "proposed" and e.get("subject") == pid:
                found = e
        return found

    def _next_id(self):
        nums = [int(p.stem[2:]) for p in self.dir.glob("P-*.json") if valid_id(p.stem)] if self.dir.is_dir() else []
        return f"P-{(max(nums) + 1) if nums else 1:04d}"

    # ---- reading ----------------------------------------------------------------------------------------------

    def get(self, pid):
        """The proposal as stored, after applying expiry."""
        return self._expire(self._read(pid))

    def list(self, status=None):
        """All proposals (optionally one status), in id order. Unreadable files are skipped."""
        out = []
        for p in sorted(self.dir.glob("P-*.json")) if self.dir.is_dir() else []:
            try:
                prop = self.get(p.stem)
            except ApprovalError:
                continue
            if status is None or prop["status"] == status:
                out.append(prop)
        return out

    def _expire(self, prop):
        if prop["status"] in ("pending", "approved") and self.clock.now().isoformat(timespec="seconds") >= prop["expires_at"]:
            prop["status"] = "expired"
            self._write(prop)
            self.audit.append("system", "expired", prop["id"], {"expires_at": prop["expires_at"]})
        return prop

    # ---- transitions ------------------------------------------------------------------------------------------

    def propose(self, action, target, payload, reason, evidence, proposed_by, risk="medium"):
        """Write a pending proposal (or an auto-approved one for an action the policy lists as auto).

        A proposal with the same fingerprint as one still pending or approved is returned as it is, not duplicated.
        """
        if not isinstance(action, str) or not action.strip():
            raise ApprovalError("action must be a non-empty string")
        if not isinstance(target, str) or not target.strip():
            raise ApprovalError("target must be a non-empty string")
        if not isinstance(payload, dict):
            raise ApprovalError("payload must be a dict")
        if not isinstance(proposed_by, str) or not proposed_by.strip():
            raise ApprovalError("proposed_by must be a non-empty string")
        if risk not in RISKS:
            raise ApprovalError(f"risk must be one of {RISKS}")
        try:
            fp = fingerprint(action, target, payload)
        except (TypeError, ValueError):
            raise ApprovalError("payload must be JSON-serialisable")
        with self._lock():
            return self._propose_locked(action, target, payload, reason, evidence, proposed_by, risk, fp)

    def _propose_locked(self, action, target, payload, reason, evidence, proposed_by, risk, fp):
        for existing in self.list():
            if existing["fingerprint"] == fp and existing["status"] in ("pending", "approved"):
                self.audit.append(proposed_by, "duplicate_proposal", existing["id"], {"fingerprint": fp})
                return existing
        now = self.clock.now()
        auto = action in self.policy["auto"]
        prop = {"id": self._next_id(), "status": "approved" if auto else "pending", "action": action, "target": target,
                "payload": payload, "reason": str(reason), "evidence": list(evidence or []), "proposed_by": proposed_by,
                "risk": risk, "created_at": now.isoformat(timespec="seconds"),
                "expires_at": (now + timedelta(days=self.policy["expiry_days"])).isoformat(timespec="seconds"),
                "fingerprint": fp, "approved_fingerprint": fp if auto else None, "decided_by": "auto" if auto else None,
                "decided_at": now.isoformat(timespec="seconds") if auto else None, "note": "", "edits": [],
                "executed_at": None, "result": None}
        self._write(prop)
        self.audit.append(proposed_by, "proposed", prop["id"], {"action": action, "target": target, "risk": risk,
                                                                 "fingerprint": fp, "auto": auto})
        if auto:
            self.audit.append("auto", "auto_approved", prop["id"], {"fingerprint": fp, "action": action})
        return prop

    def _pending(self, pid, by, verb):
        if not isinstance(by, str) or not by.strip():
            raise ApprovalError(f"{verb}: a person's name is required")
        prop = self.get(pid)
        if prop["status"] != "pending":
            raise ApprovalError(f"cannot {verb} {pid}: it is {prop['status']}, not pending")
        if fingerprint(prop["action"], prop["target"], prop["payload"]) != prop["fingerprint"]:
            raise ApprovalError(f"cannot {verb} {pid}: the file changed since it was proposed")
        return prop

    def _check_self(self, prop, by, verb):
        if self.policy["allow_self_approval"]:
            return
        logged = self._proposed_entry(prop["id"])
        if by == prop["proposed_by"] or (logged is not None and by == logged.get("actor")):
            raise ApprovalError(f"cannot {verb} {prop['id']}: {by} proposed it and the policy forbids self approval")

    def approve(self, pid, by, note=""):
        prop = self._pending(pid, by, "approve")
        self._check_self(prop, by, "approve")
        return self._decide(prop, by, note, "approved")

    def edit_and_approve(self, pid, by, new_payload, note=""):
        """Replace the payload and approve it. The old fingerprint is kept in `edits`. The new payload is what runs."""
        prop = self._pending(pid, by, "edit")
        self._check_self(prop, by, "edit")
        if not isinstance(new_payload, dict):
            raise ApprovalError("new_payload must be a dict")
        try:
            new_fp = fingerprint(prop["action"], prop["target"], new_payload)
        except (TypeError, ValueError):
            raise ApprovalError("new_payload must be JSON-serialisable")
        prop["edits"].append({"by": by, "at": self.clock.iso(), "old_fingerprint": prop["fingerprint"], "new_fingerprint": new_fp})
        prop["payload"], prop["fingerprint"] = new_payload, new_fp
        return self._decide(prop, by, note, "edited_and_approved")

    def reject(self, pid, by, note=""):
        prop = self._pending(pid, by, "reject")
        prop.update(status="rejected", decided_by=by, decided_at=self.clock.iso(), note=str(note))
        self._write(prop)
        self.audit.append(by, "rejected", pid, {"fingerprint": prop["fingerprint"], "note": str(note)})
        return prop

    def _decide(self, prop, by, note, event):
        prop.update(status="approved", decided_by=by, decided_at=self.clock.iso(), note=str(note),
                    approved_fingerprint=prop["fingerprint"])
        self._write(prop)
        self.audit.append(by, event, prop["id"], {"fingerprint": prop["fingerprint"], "note": str(note)})
        return prop

    def _approval_on_record(self, prop):
        fp = prop["approved_fingerprint"]
        return any(e.get("event") in APPROVAL_EVENTS and e.get("subject") == prop["id"]
                   and (e.get("details") or {}).get("fingerprint") == fp for e in self.audit.entries())

    def execute(self, pid, writer, by="system"):
        """Run `writer(proposal)` once, if every check passes. Returns the proposal with its result."""
        prop = self.get(pid)
        problem = self._execute_problem(prop)
        if problem:
            self.audit.append(by, "execute_refused", pid, {"reason": problem})
            raise ApprovalError(f"cannot execute {pid}: {problem}")
        try:
            result = writer(json.loads(json.dumps(prop)))
        except Exception as exc:                      # noqa: BLE001  the writer is the caller's code
            msg = scrub(f"{type(exc).__name__}: {exc}")[:300]
            self.audit.append(by, "execute_failed", pid, {"error": msg})
            raise ApprovalError(f"cannot execute {pid}: the writer failed ({msg}); the proposal stays approved")
        prop.update(status="executed", executed_at=self.clock.iso(), result=result)
        self._write(prop)
        self.audit.append(by, "executed", pid, {"fingerprint": prop["fingerprint"], "target": prop["target"]})
        return prop

    def _execute_problem(self, prop):
        st = prop["status"]
        if st != "approved":
            return {"executed": "it was already executed", "expired": "it has expired"}.get(st, f"it is {st}, not approved")
        if fingerprint(prop["action"], prop["target"], prop["payload"]) != prop["approved_fingerprint"] \
                or prop["fingerprint"] != prop["approved_fingerprint"]:
            return "the file changed after approval (fingerprint mismatch)"
        logged = self._proposed_entry(prop["id"])
        if logged is not None:
            try:
                limit = datetime.fromisoformat(logged["ts"]) + timedelta(days=self.policy["expiry_days"])
            except (KeyError, ValueError, TypeError):
                return "the audit log has no readable proposal time for it"
            if self.clock.now() >= limit:
                return "it is older than the policy allows from the time the audit log recorded (expires_at in the file was changed)"
        verdict = verify_audit(self.audit.path)
        if not verdict.ok:
            return f"the audit log failed verification at line {verdict.line}: {verdict.reason}"
        if any(e.get("event") == "executed" and e.get("subject") == prop["id"] for e in self.audit.entries()):
            return "the audit log shows it was already executed"
        if not self._approval_on_record(prop):
            return "no approval for this exact content is on record in the audit log"
        return None
