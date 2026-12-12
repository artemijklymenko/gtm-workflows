"""CRM stand-in: campaign members, tasks and notes held in files. Upserts are idempotent: writing the same content again changes nothing."""
from pathlib import Path

from .common import fmt_dt, read_csv, write_csv

MEMBER_FIELDS = ["member_key", "webinar_id", "email", "name", "company_typed", "account_id", "member_status", "category", "category_reason", "score", "band", "follow_up", "suppression", "updated_at"]
TASK_FIELDS = ["task_key", "webinar_id", "person_key", "team", "kind", "owner_id", "owner_name", "account_id", "deal_id", "title", "body", "priority", "queued_at", "due_by", "status", "updated_at"]
NOTE_FIELDS = ["note_key", "webinar_id", "person_key", "team", "owner_id", "owner_name", "account_id", "deal_id", "title", "body", "queued_at", "status", "updated_at"]
LOG_FIELDS = ["run_id", "object", "key", "action", "detail"]
BOOKKEEPING = {"updated_at"}
FIELDS = {"member": MEMBER_FIELDS, "task": TASK_FIELDS, "note": NOTE_FIELDS}
KEYCOL = {"member": "member_key", "task": "task_key", "note": "note_key"}
FILES = {"member": "crm_campaign_members.csv", "task": "crm_tasks.csv", "note": "crm_notes.csv"}


class CRMStore:
    def __init__(self):
        self.data = {"member": {}, "task": {}, "note": {}}
        self.log = []

    @classmethod
    def load(cls, out_dir):
        s = cls()
        for obj, fn in FILES.items():
            p = Path(out_dir) / fn
            if p.exists():
                for r in read_csv(p):
                    s.data[obj][r[KEYCOL[obj]]] = r
        return s

    def save(self, out_dir):
        for obj, fn in FILES.items():
            rows = [self.data[obj][k] for k in sorted(self.data[obj])]
            write_csv(Path(out_dir) / fn, rows, FIELDS[obj])
        write_csv(Path(out_dir) / "crm_write_log.csv", self.log, LOG_FIELDS)

    def get(self, obj, key):
        return self.data[obj].get(key)

    def upsert(self, obj, key, fields, run_id, now, keep=()):
        """fields: the full desired record without bookkeeping. keep: field names whose existing value is kept (for example queued_at once released)."""
        rec = {k: ("" if v is None else str(v)) for k, v in fields.items()}
        rec[KEYCOL[obj]] = key
        old = self.data[obj].get(key)
        if old is None:
            rec["updated_at"] = fmt_dt(now)
            self.data[obj][key] = rec
            self.log.append({"run_id": run_id, "object": obj, "key": key, "action": "created", "detail": ""})
            return "created"
        for k in keep:
            rec[k] = old.get(k, rec.get(k, ""))
        changed = sorted(k for k in FIELDS[obj] if k not in BOOKKEEPING and k != KEYCOL[obj] and str(old.get(k, "")) != str(rec.get(k, "")))
        if not changed:
            return "unchanged"
        rec["updated_at"] = fmt_dt(now)
        self.data[obj][key] = rec
        self.log.append({"run_id": run_id, "object": obj, "key": key, "action": "updated", "detail": ";".join(changed)})
        return "updated"

    def counts(self, run_id):
        c = {"created": 0, "updated": 0}
        for r in self.log:
            if r["run_id"] == run_id:
                c[r["action"]] += 1
        return c
