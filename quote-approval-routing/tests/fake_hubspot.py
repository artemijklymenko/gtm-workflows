"""An in-memory stand-in for the HubSpot client, for the seed and compare tests. No network.

It behaves like a correct HubSpot: a calculated property is filled in from the offline simulator when a record is read,
a line item is rolled up onto the quotes it is associated with, and every value comes back as a string.
Hooks let a test make it misbehave: `blank_reads` (values blank for the first N reads), `override` (a wrong value),
`always_blank` (never calculated), `fail_on` (an HTTP error). It raises on PATCH and DELETE, because neither step may send them.
"""

import re
from decimal import Decimal

import render_formulas
from client import HubSpotError
from formula_eval import compute_properties, roll_up
from quote_mapping import typed_values
from render_formulas import load_policy

DEFINITIONS = render_formulas.render(load_policy())["properties"]


def as_text(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class FakeHubSpot:
    verified = True

    def __init__(self, properties=None):
        self.records = {"quotes": {}, "line_items": {}}
        self.links = {}                      # quote id -> [line ids], in the order they were associated
        self.calls = []                      # (method, path)
        self.created = []                    # (object, id, name)
        self.next_id = 1000
        names = {"quotes": {"hs_title", "hs_currency"}, "line_items": {"name"}}
        for d in DEFINITIONS:
            names[d["objectType"]].add(d["name"])
        for obj in names:
            names[obj] |= {"price", "quantity", "hs_discount_percentage", "recurringbillingfrequency"} if obj == "line_items" else set()
        self.properties = properties or names
        self.reads = {}                      # record id -> number of GET reads
        self.blank_reads = 0                 # calculated values come back blank on the first N reads of a record
        self.override = {}                   # (record id, property) -> value
        self.always_blank = set()            # (record id, property)
        self.fail_on = []                    # (method, substring): raise HubSpotError

    # --- helpers -----------------------------------------------------------------------------------
    def add_record(self, obj, props):
        self.next_id += 1
        record_id = str(self.next_id)
        self.records[obj][record_id] = dict(props)
        return record_id

    def values(self, obj, record_id):
        props = self.records[obj][record_id]
        calculated = {d["name"] for d in DEFINITIONS if d["objectType"] == obj and d["kind"] == "calculated"}
        if obj == "line_items":
            result = compute_properties(DEFINITIONS, "line_items", typed_values(props))
        else:
            lines = [compute_properties(DEFINITIONS, "line_items", typed_values(self.records["line_items"][i]))
                     for i in self.links.get(record_id, [])]
            quote = typed_values(props)
            quote.update(roll_up(DEFINITIONS, lines))
            result = compute_properties(DEFINITIONS, "quotes", quote)
        out = {name: props.get(name) for name in props}
        for name in calculated:
            out[name] = as_text(result.get(name)) if self.reads[record_id] > self.blank_reads else None
            if (record_id, name) in self.override:
                out[name] = self.override[(record_id, name)]
            if (record_id, name) in self.always_blank:
                out[name] = None
        return out

    # --- the client interface the steps use -------------------------------------------------------
    def request(self, method, path, params=None, body=None, ok_statuses=(), attempts=4):
        self.calls.append((method, path))
        for fail_method, text in self.fail_on:
            if method == fail_method and path == text:
                raise HubSpotError(f"{method} {path} -> 400: injected")
        if method in ("PATCH", "DELETE"):
            raise AssertionError(f"{method} {path} must never be sent")
        match = re.fullmatch(r"/crm/v3/properties/(\w+)", path)
        if method == "GET" and match:
            return {"results": [{"name": n} for n in sorted(self.properties[match.group(1)])]}
        match = re.fullmatch(r"/crm/v3/objects/(\w+)/search", path)
        if method == "POST" and match:
            obj, flt = match.group(1), body["filterGroups"][0]["filters"][0]
            hits = [{"id": i, "properties": {flt["propertyName"]: p.get(flt["propertyName"])}}
                    for i, p in self.records[obj].items() if p.get(flt["propertyName"]) == flt["value"]]
            return {"results": hits}
        match = re.fullmatch(r"/crm/v3/objects/(\w+)", path)
        if method == "POST" and match:
            obj = match.group(1)
            price = body["properties"].get("price")
            if obj == "line_items" and price not in (None, "") and float(price) < 0:     # as HubSpot did, 2026-12-01
                raise HubSpotError(f"POST {path} -> 400: Price: '{price}' was not valid (must not be negative)")
            record_id = self.add_record(obj, body["properties"])
            self.created.append((obj, record_id, body["properties"].get("hs_title") or body["properties"].get("name")))
            return {"id": record_id, "properties": body["properties"]}
        match = re.fullmatch(r"/crm/v3/objects/(\w+)/(\d+)", path)
        if method == "GET" and match:
            obj, record_id = match.groups()
            self.reads[record_id] = self.reads.get(record_id, 0) + 1
            wanted = (params or {}).get("properties", "").split(",")
            values = self.values(obj, record_id)
            return {"id": record_id, "properties": {n: values.get(n) for n in wanted if n in values or n in self.properties[obj]}}
        match = re.fullmatch(r"/crm/v4/objects/line_items/(\d+)/associations/default/quotes/(\d+)", path)
        if method == "PUT" and match:
            line_id, quote_id = match.groups()
            self.links.setdefault(quote_id, [])
            if line_id not in self.links[quote_id]:
                self.links[quote_id].append(line_id)
            return {"status": "ok"}
        match = re.fullmatch(r"/crm/v4/objects/quotes/(\d+)/associations/line_items", path)
        if method == "GET" and match:
            return {"results": [{"toObjectId": int(i)} for i in self.links.get(match.group(1), [])]}
        raise AssertionError(f"unexpected call {method} {path}")

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, body, **kwargs):
        return self.request("POST", path, body=body, **kwargs)

    def writes(self):
        """Calls that change HubSpot: everything except GET and the read-only search."""
        return [(m, p) for m, p in self.calls if m != "GET" and not p.endswith("/search")]
