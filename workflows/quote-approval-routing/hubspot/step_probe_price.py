"""Step probe_price: can a line item hold a negative price? One probe line, never associated with a quote.

Why: seed was refused on `POST /crm/v3/objects/line_items` with a negative `price` (INVALID_PRICE, "must not be
negative"). This step tests whether an update to a negative price is accepted on a record created with price 0.
Writes only one record named `NB-TEST probe-negative-price`. Reads it back. Saves results/probe_price.json.
Re-runs find the record by name and do not create a second one.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
NAME = "NB-TEST probe-negative-price"


def run(client):
    log = []

    def note(label, status, data):
        log.append({"label": label, "status": status, "reply": data})
        print(f"[{status}] {label} -> {json.dumps(data)[:400]}")

    search = {"filterGroups": [{"filters": [{"propertyName": "name", "operator": "EQ", "value": NAME}]}],
              "properties": ["name", "price"], "limit": 5}
    found = client.post("/crm/v3/objects/line_items/search", search).get("results", [])
    if len(found) > 1:
        raise SystemExit(f"STOP: {len(found)} records named {NAME}")
    if found:
        record_id = found[0]["id"]
        note("found existing probe line", 200, {"id": record_id, "price": found[0]["properties"].get("price")})
    else:
        status, data = client.attempt("POST", "/crm/v3/objects/line_items",
                                      {"properties": {"name": NAME, "price": "0", "quantity": "1"}})
        note("create probe line with price 0", status, data)
        if status not in (200, 201):
            raise SystemExit("STOP: probe line could not be created")
        record_id = data["id"]
    for label, value in (("patch price to -5", "-5"), ("patch price to -0.5", "-0.5")):
        status, data = client.attempt("PATCH", f"/crm/v3/objects/line_items/{record_id}", {"properties": {"price": value}})
        note(label, status, data)
        if status == 200:
            break
    status, data = client.attempt("GET", f"/crm/v3/objects/line_items/{record_id}", params={"properties": "name,price,quantity"})
    note("read back", status, data)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "probe_price.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
