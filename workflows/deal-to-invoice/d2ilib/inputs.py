"""The generated inputs and the record store: the CRM and billing records as the pipeline sees them, with owner corrections applied over time.

Reads inputs/ only.
"""
from datetime import datetime
from pathlib import Path

from .config import REPO_ROOT
from .crm import read_csv
from .generate_inputs import FILES


class Inputs:
    def __init__(self, billing, corrections, edits, close_times, baseline):
        self.billing = {r["customer_id"]: r for r in billing}
        self.corrections = corrections
        self.edits = edits
        self.close_times = {r["deal_id"]: datetime.fromisoformat(r["closed_at"]) for r in close_times}
        self.baseline = {r["deal_id"]: r for r in baseline}


def load_inputs(cfg, inputs_dir=None):
    d = Path(inputs_dir) if inputs_dir else REPO_ROOT / cfg["inputs_dir"]
    return Inputs(*(read_csv(d / FILES[k]) for k in ("billing", "corrections", "edits", "close_times", "baseline")))


class RecordStore:
    """Mutable view of the records. `edits` are applied at the start. `fix` applies the corrections a fix row brings in."""

    def __init__(self, crm, inputs, cfg):
        self.crm, self.inputs, self.cfg = crm, inputs, cfg
        self._billing = {k: dict(v) for k, v in inputs.billing.items()}
        self._lines, self._quotes = {}, {}
        for e in inputs.edits:
            self._line(e["quote_id"], e["line_number"])[e["field"]] = e["value"]

    def _line(self, quote_id, line_number):
        for ln in self.lines(quote_id):
            if ln["line_number"] == str(line_number):
                return ln
        raise KeyError((quote_id, line_number))

    def lines(self, quote_id):
        if quote_id not in self._lines:
            self._lines[quote_id] = [dict(ln) for ln in self.crm.lines[quote_id]]
        return self._lines[quote_id]

    def quote(self, quote_id):
        if quote_id not in self._quotes:
            self._quotes[quote_id] = dict(self.crm.quotes[quote_id])
        return self._quotes[quote_id]

    def billing(self, customer_id):
        return self._billing[customer_id]

    def fix(self, deal_id, reason):
        """Apply the corrections that belong to this reason for this deal. Returns how many fields changed."""
        wanted = set(self.cfg["gate"]["fix_fields"].get(reason, []))
        if not wanted or deal_id not in self.crm.quote_by_deal:
            return 0
        quote_id = self.crm.quote_by_deal[deal_id]["quote_id"]
        customer_id = self.crm.customer_id(deal_id)
        n = 0
        for c in self.inputs.corrections:
            if f"{c['scope']}:{c['field']}" not in wanted:
                continue
            if c["scope"] == "billing" and c["key"] == customer_id:
                self._billing[customer_id][c["field"]] = c["value"]
                n += 1
            elif c["scope"] == "crm" and c["key"] == quote_id:
                self._line(quote_id, c["line_number"])[c["field"]] = c["value"]
                n += 1
            elif c["scope"] == "crm_quote" and c["key"] == quote_id:
                self.quote(quote_id)[c["field"]] = c["value"]
                n += 1
        return n
