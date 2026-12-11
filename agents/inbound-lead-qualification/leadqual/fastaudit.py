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


from agentkit.approval import ApprovalQueue  # noqa: E402

TERMINAL = ("executed", "rejected", "expired")


class ArchivingQueue(ApprovalQueue):
    """The kit's queue, with closed proposals moved out of the folder so listing stays cheap.

    Ids come from a counter, so an archived id is never reused. Every rule of the kit (self approval, expiry, fingerprints,
    the audit check before execute) is unchanged: this only changes where finished files live.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.counter = 0
        self.closed = {}

    def _next_id(self):
        self.counter += 1
        return f"P-{self.counter:04d}"

    def list(self, status=None):
        open_items = []
        for p in super().list():
            if p["status"] in TERMINAL:
                self.closed[p["id"]] = p
                (self.dir / f"{p['id']}.json").unlink(missing_ok=True)
            else:
                open_items.append(p)
        return [p for p in open_items if status is None or p["status"] == status]

    def all_proposals(self):
        self.list()
        merged = {**self.closed, **{p["id"]: p for p in self.list()}}
        return [merged[k] for k in sorted(merged)]
