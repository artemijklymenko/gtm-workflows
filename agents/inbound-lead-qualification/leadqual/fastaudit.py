"""An audit log that keeps its last entry in memory, so appending does not re-read the file.

Same file format and same hash chain as the shared kit. Only `_last` differs, and only after the first call.
"""
from agentkit.audit import AuditLog


class FastAuditLog(AuditLog):
    def __init__(self, path, clock):
        super().__init__(path, clock)
        self._cache = None

    def _last(self):
        if self._cache is None:
            self._cache = super()._last()
        return self._cache

    def append(self, actor, event, subject, details=None):
        entry = super().append(actor, event, subject, details)
        self._cache = (entry["seq"], entry["hash"])
        return entry


from agentkit.approval import ApprovalError, ApprovalQueue, valid_id  # noqa: E402

TERMINAL = ("executed", "rejected", "expired")


class ArchivingQueue(ApprovalQueue):
    """The kit's queue, with closed proposals moved to a `closed/` folder so listing the open ones stays cheap.

    Every rule of the kit (self approval, expiry, fingerprints, the audit check before execute, refused transitions) is the
    kit's own code. Reads fall back to `closed/`, so a closed proposal is refused with the same message as in the kit.
    Ids never repeat: the next id is above every file in either folder and every id the audit log has seen.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.closed_dir = self.dir / "closed"
        self.counter = None

    def _highest(self):
        nums = [int(p.stem[2:]) for d in (self.dir, self.closed_dir) if d.is_dir() for p in d.glob("P-*.json") if valid_id(p.stem)]
        nums += [int(e["subject"][2:]) for e in self.audit.entries() if valid_id(str(e.get("subject")))]
        return max(nums, default=0)

    def _next_id(self):
        self.counter = (self._highest() if self.counter is None else self.counter) + 1
        return f"P-{self.counter:04d}"

    def _read(self, pid):
        try:
            return super()._read(pid)
        except ApprovalError:
            if (self.closed_dir / f"{pid}.json").is_file():
                return self._read_from(self.closed_dir, pid)
            raise

    def _read_from(self, folder, pid):
        saved, self.dir = self.dir, folder
        try:
            return super()._read(pid)
        finally:
            self.dir = saved

    def list(self, status=None):
        open_items = []
        for p in super().list():
            if p["status"] in TERMINAL:
                self.closed_dir.mkdir(parents=True, exist_ok=True)
                (self.dir / f"{p['id']}.json").replace(self.closed_dir / f"{p['id']}.json")
            else:
                open_items.append(p)
        return [p for p in open_items if status is None or p["status"] == status]

    def all_proposals(self):
        self.list()
        found = {p["id"]: p for p in self.list()}
        for f in sorted(self.closed_dir.glob("P-*.json")) if self.closed_dir.is_dir() else []:
            found[f.stem] = self._read_from(self.closed_dir, f.stem)
        return [found[k] for k in sorted(found)]
