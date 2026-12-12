"""The overlay: where approved changes land. The shared data files are never edited.

One JSON line per applied proposal. A deal's effective values are the shared row with the overlay lines applied in order.
Applying is idempotent on the proposal id, so a retry after a crash cannot write twice.

The file has no gate of its own that a person could skip: `apply` refuses unless the approval queue holds a proposal with that
id that is approved (or already executed), unchanged since approval, and carrying exactly these changes. Lines that are read
back are honoured on the same test, so a line added by hand is ignored and reported.
"""
import json
from pathlib import Path

from agentkit.approval import fingerprint, valid_id

FIELD_TO_COLUMN = {"next_step": "next_step", "close_date": "close_date", "amount_eur": "amount_eur", "stage": "current_stage"}
EDITABLE = tuple(FIELD_TO_COLUMN)


class OverlayRefused(Exception):
    """A write without an approved proposal behind it."""


class Overlay:
    def __init__(self, path, queue):
        self.path = Path(path)
        self.queue = queue
        self.problems = []

    def _backing_problem(self, proposal_id, deal_id, changes):
        """Why no approved proposal stands behind this change, or None when one does. Reads the proposal file without side effects."""
        if not valid_id(proposal_id):
            return f"{str(proposal_id)[:20]!r} is not a proposal id"
        path = self.queue.dir / f"{proposal_id}.json"
        try:
            prop = json.loads(path.read_text())
            pl = prop["payload"]
            status, fp, approved = prop["status"], prop["fingerprint"], prop["approved_fingerprint"]
            matches = prop["action"] == "update_deal" and pl["deal_id"] == deal_id and pl["changes"] == changes
            intact = fingerprint(prop["action"], prop["target"], pl) == fp == approved
        except (OSError, ValueError, KeyError, TypeError):
            return f"no readable proposal {proposal_id}"
        if status not in ("approved", "executed"):
            return f"{proposal_id} is {status}, not approved"
        if not intact:
            return f"{proposal_id} changed after approval"
        if not matches:
            return f"{proposal_id} does not carry these changes"
        return None

    def entries(self):
        self.problems = []
        out = []
        if not self.path.is_file():
            return out
        for n, line in enumerate(self.path.read_text().splitlines(), start=1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                if not (isinstance(e, dict) and isinstance(e.get("changes"), dict) and isinstance(e.get("deal_id"), str)):
                    raise ValueError("not an overlay entry")
                why = self._backing_problem(e.get("proposal_id"), e["deal_id"], e["changes"])
                if why:
                    self.problems.append(f"{self.path.name} line {n} was ignored: {why}")
                    continue
                out.append(e)
            except ValueError:
                self.problems.append(f"{self.path.name} line {n} is not a valid overlay entry")
        return out

    def by_deal(self):
        table = {}
        for e in self.entries():
            table.setdefault(e["deal_id"], []).append(e)
        return table

    def effective(self, deal, entries=None):
        """The deal row with overlay changes applied. Adds next_step (None until set) and stage_changed_on."""
        row = dict(deal)
        row.setdefault("next_step", None)
        row["stage_changed_on"] = None
        row["overlay_proposals"] = []
        for e in (entries if entries is not None else self.by_deal().get(deal["deal_id"], [])):
            for field, value in e["changes"].items():
                col = FIELD_TO_COLUMN.get(field)
                if col:
                    row[col] = value
                    if field == "stage":
                        row["stage_changed_on"] = e.get("applied_on")
            row["overlay_proposals"].append(e.get("proposal_id"))
        return row

    def apply(self, proposal_id, deal_id, changes, previous, by, on):
        """Append one line unless this proposal was already applied. Returns the line. Refuses without an approved proposal."""
        why = self._backing_problem(proposal_id, deal_id, changes)
        if why:
            raise OverlayRefused(f"overlay write refused: {why}")
        for e in self.entries():
            if e.get("proposal_id") == proposal_id:
                return e
        entry = {"seq": len(self.entries()) + 1, "proposal_id": proposal_id, "deal_id": deal_id, "changes": changes, "previous": previous,
                 "applied_by": by, "applied_on": on}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as f:
            f.write(json.dumps(entry, sort_keys=True, ensure_ascii=True) + "\n")
        return entry
