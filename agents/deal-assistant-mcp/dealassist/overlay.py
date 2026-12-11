"""The overlay: where approved changes land. The shared data files are never edited.

One JSON line per applied proposal. A deal's effective values are the shared row with the overlay lines applied in order.
Applying is idempotent on the proposal id, so a retry after a crash cannot write twice.
"""
import json
from pathlib import Path

FIELD_TO_COLUMN = {"next_step": "next_step", "close_date": "close_date", "amount_eur": "amount_eur", "stage": "current_stage"}
EDITABLE = tuple(FIELD_TO_COLUMN)


class Overlay:
    def __init__(self, path):
        self.path = Path(path)
        self.problems = []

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
        """Append one line unless this proposal was already applied. Returns the line."""
        for e in self.entries():
            if e.get("proposal_id") == proposal_id:
                return e
        entry = {"seq": len(self.entries()) + 1, "proposal_id": proposal_id, "deal_id": deal_id, "changes": changes, "previous": previous,
                 "applied_by": by, "applied_on": on}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as f:
            f.write(json.dumps(entry, sort_keys=True, ensure_ascii=True) + "\n")
        return entry
