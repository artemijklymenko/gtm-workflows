"""Stand-in enrichment. Called only for business-domain registrants with no account. Counts every lookup."""
from pathlib import Path

from .common import read_csv


class Enricher:
    def __init__(self, inputs_dir, crm):
        self.crm = crm
        self.rows = {r["domain"]: r for r in read_csv(Path(inputs_dir) / "enrichment.csv")}
        self.lookups = 0

    def lookup(self, domain, cfg):
        """Returns dict(found, industry, employees, country, vertical, segment_id, gaps)."""
        self.lookups += 1
        r = self.rows.get(domain)
        if not r:
            return {"found": False, "industry": "", "employees": None, "country": "", "vertical": "", "segment_id": "", "gaps": ["no_row"]}
        gaps = []
        industry = r["industry"].strip()
        if not industry:
            gaps.append("industry")
        try:
            employees = int(r["employees"])
        except ValueError:
            employees = None
            gaps.append("employees")
        vertical = cfg["enrichment"]["industry_to_vertical"].get(industry, "")
        seg = self.crm.segment_for(vertical, employees) if vertical and employees is not None else None
        return {"found": True, "industry": industry, "employees": employees, "country": r["country"], "vertical": vertical, "segment_id": seg or "", "gaps": gaps}
