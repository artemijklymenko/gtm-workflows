"""Step seed: create the test quotes and their line items in the sandbox, so that compare can read them.

Written, NOT run. Read DESIGN.md section 8 (amendment "seed and compare") first.

What it does, per case in seed_cases.yaml:
- finds the quote "NB-TEST <case id>" in state/seed.json, or by exact title search, or creates it (with an explicit hs_currency);
- does the same for each line item "NB-TEST <case id> / L<n> <name>";
- associates each line item with its quote (default association) and reads the association back.
It never updates, archives or deletes anything, and it only writes records whose name starts with NB-TEST.
A second run creates nothing. Writes state/seed.json (case id to record IDs) and results/seed.json (counts only).
"""

import json
from pathlib import Path

from client import Abort, EXIT_API_ERROR, HubSpotError
from render_formulas import load_policy, render
from seed_cases import PREFIX, build_cases, case_properties, quote_title

HERE = Path(__file__).resolve().parent
STATE = HERE / "state"
RESULTS = HERE / "results"
ALLOW_SEED_WITHOUT_QUOTE_CALCULATIONS = False   # off: a record made before its calculations exist is never calculated
MAX_FAILURES_IN_A_ROW = 2
OBJECTS = {"quotes": "hs_title", "line_items": "name"}


class Seeder:
    def __init__(self, client, state):
        self.client = client
        self.state = state          # {"cases": {case id: {"quote_id", "lines": [ids]}}}
        self.counts = {"quotes_created": 0, "quotes_existing": 0, "lines_created": 0, "lines_existing": 0,
                       "associations_created": 0, "associations_existing": 0, "adopted_by_search": 0}

    # --- Guarded access ---------------------------------------------------------------------------

    @staticmethod
    def owned(name):
        """Only names that this step chose may be written. Everything else is left alone."""
        if not isinstance(name, str) or not name.startswith(f"{PREFIX} "):
            raise Abort(f"Refusing to touch a record named {name!r}: it does not start with {PREFIX}", EXIT_API_ERROR)
        return name

    def search(self, obj, name):
        """IDs of records whose name equals `name` exactly. Read only."""
        field = OBJECTS[obj]
        body = {"filterGroups": [{"filters": [{"propertyName": field, "operator": "EQ", "value": name}]}],
                "properties": [field], "limit": 5}
        reply = self.client.post(f"/crm/v3/objects/{obj}/search", body)
        return [r["id"] for r in reply.get("results", []) if r.get("properties", {}).get(field) == name]

    def create(self, obj, props):
        self.owned(props[OBJECTS[obj]])
        return self.client.post(f"/crm/v3/objects/{obj}", {"properties": props})["id"]

    # --- One record ---------------------------------------------------------------------------------

    def find_or_create(self, obj, props, known_id, created_key, existing_key):
        name = self.owned(props[OBJECTS[obj]])
        if known_id:
            self.counts[existing_key] += 1
            return known_id
        found = self.search(obj, name)
        if len(found) > 1:
            raise Abort(f"{len(found)} {obj} are named {name!r}. Nothing was written for it. A person must decide which to keep.",
                        EXIT_API_ERROR)
        if found:
            self.counts[existing_key] += 1
            self.counts["adopted_by_search"] += 1
            return found[0]
        record_id = self.create(obj, props)
        self.counts[created_key] += 1
        return record_id

    def associated_line_ids(self, quote_id):
        reply = self.client.get(f"/crm/v4/objects/quotes/{quote_id}/associations/line_items")
        return {str(item["toObjectId"]) for item in reply.get("results", [])}

    def seed_case(self, case):
        quote_props, line_props = case_properties(case)
        entry = self.state["cases"].get(case["id"], {})
        quote_id = self.find_or_create("quotes", quote_props, entry.get("quote_id"), "quotes_created", "quotes_existing")
        entry = {"quote_id": quote_id, "title": quote_props["hs_title"], "lines": list(entry.get("lines", []))}
        self.state["cases"][case["id"]] = entry          # saved by the caller after every case
        while len(entry["lines"]) < len(line_props):
            entry["lines"].append(None)
        for index, props in enumerate(line_props):
            entry["lines"][index] = self.find_or_create("line_items", props, entry["lines"][index],
                                                        "lines_created", "lines_existing")
        linked = self.associated_line_ids(quote_id)
        added = 0
        for line_id in entry["lines"]:
            if line_id in linked:
                self.counts["associations_existing"] += 1
                continue
            self.client.request("PUT", f"/crm/v4/objects/line_items/{line_id}/associations/default/quotes/{quote_id}")
            self.counts["associations_created"] += 1
            added += 1
        missing = set(entry["lines"]) - self.associated_line_ids(quote_id) if added else set()   # read back what was just written
        if missing:
            raise HubSpotError(f"case {case['id']}: line items {sorted(missing)} are not associated with quote {quote_id} "
                               "after the association call")


def missing_properties(client):
    """nb_ properties that the generated definitions list but HubSpot does not have yet."""
    missing = []
    for obj in ("quotes", "line_items"):
        have = {p["name"] for p in client.get(f"/crm/v3/properties/{obj}")["results"]}
        missing += [f"{obj}.{d['name']}" for d in render(load_policy())["properties"]
                    if d["objectType"] == obj and d["name"] not in have]
    return missing


def save(state, counts=None, by_category=None, failures=None, skipped=None):
    STATE.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    (STATE / "seed.json").write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if counts is not None:
        summary = {"cases": sum(by_category.values()), "by_category": by_category, **counts,
                   "failures": failures, "skipped_cases": len(skipped)}
        (RESULTS / "seed.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return summary


def run(client):
    missing = missing_properties(client)
    if missing and not ALLOW_SEED_WITHOUT_QUOTE_CALCULATIONS:
        raise Abort(f"STOP: {len(missing)} of the nb_ properties do not exist yet (first: {missing[:3]}). A quote made now "
                    "would never be calculated. Create the rollups in the UI and run create_properties first. Nothing was created.",
                    EXIT_API_ERROR)
    policy = load_policy()
    cases, skipped = build_cases(policy)
    path = STATE / "seed.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"cases": {}}
    seeder = Seeder(client, state)
    failures, in_a_row = [], 0
    by_category = {}
    for case in cases:
        by_category[case["category"]] = by_category.get(case["category"], 0) + 1
    for case in cases:
        try:
            seeder.seed_case(case)
            in_a_row = 0
            print(f"ok {case['id']}")
        except Abort:
            save(state)
            raise
        except HubSpotError as error:
            failures.append({"case": case["id"], "error": str(error)[:600]})
            in_a_row += 1
            print(f"FAILED {case['id']}: {str(error)[:300]}")
            if in_a_row >= MAX_FAILURES_IN_A_ROW:
                print(f"STOP: {in_a_row} failed cases in a row")
                break
        save(state)
    summary = save(state, seeder.counts, by_category, failures, skipped)
    print("seed summary:", json.dumps(summary, sort_keys=True))
    if failures:
        raise HubSpotError(f"{len(failures)} case(s) failed; see results/seed.json")
