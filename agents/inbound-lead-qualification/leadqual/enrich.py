"""Step 3: stand-in enrichment keyed by email domain. A gap or an outage never stops a lead."""
from datetime import datetime
from pathlib import Path

from .common import as_dt, read_csv

FIELDS = ("employees", "field_workers", "vertical")


class Enrichment:
    def __init__(self, inputs_dir):
        d = Path(inputs_dir)
        p = d / "enrichment.csv"
        self.available = p.is_file()
        self.rows = {r["domain"]: r for r in read_csv(p)} if self.available else {}
        o = d / "enrichment_outages.csv"
        self.outages = [(as_dt(r["start"]), as_dt(r["end"])) for r in read_csv(o)] if o.is_file() else []
        self.lookups = 0

    def down(self, when):
        return any(a <= when <= b for a, b in self.outages)

    def lookup(self, lead):
        """Returns {status, data, gaps}. status: found, not_found, down, personal_email, unavailable."""
        if lead["personal_email"]:
            return {"status": "personal_email", "data": {}, "gaps": ["enrichment_not_applicable"]}
        if not self.available:
            return {"status": "unavailable", "data": {}, "gaps": ["enrichment_unavailable"]}
        self.lookups += 1
        if self.down(lead["submitted_at"]):
            return {"status": "down", "data": {}, "gaps": ["enrichment_down"]}
        row = self.rows.get(lead["domain"])
        if row is None:
            return {"status": "not_found", "data": {}, "gaps": ["enrichment_not_found"]}
        data = {}
        for f in FIELDS:
            v = (row.get(f) or "").strip()
            if v == "":
                continue
            data[f] = int(v) if f != "vertical" and v.lstrip("-").isdigit() else v
        gaps = [f"enrichment_missing_{f}" for f in FIELDS if f not in data]
        return {"status": "found", "data": data, "gaps": gaps}
