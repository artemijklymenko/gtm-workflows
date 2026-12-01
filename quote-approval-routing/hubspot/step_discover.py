"""Step discover: read-only look at the sandbox. Writes JSON files to hubspot/discovery/.

Only GET calls, plus one POST to the search endpoint (a read) to count records.
Saves counts, names and property definitions. User IDs are stripped, and no record data is saved.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "discovery"
OBJECTS = ["quotes", "line_items"]
DROP_KEYS = {"createdUserId", "updatedUserId"}            # user IDs: never saved
ACCOUNT_KEYS = ["portalId", "accountType", "timeZone", "companyCurrency", "dataHostingLocation"]
# Standard properties that quote_mapping.py and render_formulas.py rely on.
NEEDED = {
    "quotes": ["hs_title", "hs_currency"],
    "line_items": ["name", "price", "quantity", "hs_discount_percentage", "recurringbillingfrequency"],
}


def save(name, data):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"saved discovery/{name}")


def clean(definition):
    return {k: v for k, v in definition.items() if k not in DROP_KEYS}


def is_calculated(definition):
    return bool(definition.get("calculated")) or "calculation" in str(definition.get("fieldType", "")) \
        or bool(definition.get("calculationFormula"))


def try_get(client, path, params=None):
    """GET that returns (status, body) and never raises on 4xx. Body is kept short."""
    try:
        return 200, client.get(path, params=params)
    except Exception as error:                              # noqa: BLE001 - discovery reports everything
        text = str(error)
        status = text.split("->")[1].split(":")[0].strip() if "->" in text else "error"
        return status, text[:400]


def run(client):
    account = {k: client.account.get(k) for k in ACCOUNT_KEYS}
    print("Account fields:", account)
    result = {"account": account, "account_keys_returned": sorted(client.account.keys())}

    # Which objects answer, and how many records exist (counts only).
    access = {}
    for obj in OBJECTS + ["products", "deals"]:
        status, body = try_get(client, f"/crm/v3/objects/{obj}", {"limit": 1})
        access[obj] = {"list_status": status}
        try:
            count = client.post(f"/crm/v3/objects/{obj}/search", {"limit": 1}, ok_statuses=(400, 403, 404))
            access[obj]["total_records"] = count.get("total") if isinstance(count, dict) else None
        except Exception as error:                          # noqa: BLE001
            access[obj]["search_error"] = str(error)[:300]
    result["object_access"] = access

    # Tier hints: endpoints that exist only on some plans. Status codes only.
    tier = {}
    for label, path in [("pipelines_quotes", "/crm/v3/pipelines/quotes"),
                        ("schemas", "/crm/v3/schemas"),
                        ("workflows_v4", "/automation/v4/flows"),
                        ("business_units", "/business-units/v3/business-units/user/0")]:
        status, _ = try_get(client, path)
        tier[label] = status
    result["tier_hints_status_codes"] = tier
    save("account.json", result)

    summary = {}
    for obj in OBJECTS:
        groups = client.get(f"/crm/v3/properties/{obj}/groups")["results"]
        props = client.get(f"/crm/v3/properties/{obj}")["results"]
        by_name = {p["name"]: p for p in props}
        calculated = [clean(p) for p in props if is_calculated(p)]
        custom = [p["name"] for p in props if not p.get("hubspotDefined")]
        keys_seen = sorted({k for p in props for k in p})
        save(f"{obj}_groups.json", [clean(g) for g in groups])
        save(f"{obj}_calculated_properties.json", calculated)
        save(f"{obj}_property_names.json", sorted(by_name))
        needed = {}
        for name in NEEDED[obj]:
            p = by_name.get(name)
            needed[name] = None if p is None else {k: p.get(k) for k in
                                                   ("type", "fieldType", "calculated", "readOnlyValue", "hubspotDefined")}
        summary[obj] = {
            "property_count": len(props),
            "group_names": sorted(g["name"] for g in groups),
            "calculated_property_names": sorted(p["name"] for p in calculated),
            "custom_property_names": sorted(custom),
            "nb_property_names": sorted(n for n in by_name if n.startswith("nb_")),
            "has_group_nb_approval": any(g["name"] == "nb_approval" for g in groups),
            "property_keys_seen": keys_seen,
            "needed_standard_properties": needed,
        }
        # One sample of a full property definition, for the accepted shape.
        sample = by_name.get("hs_title" if obj == "quotes" else "price")
        summary[obj]["sample_definition"] = clean(sample) if sample else None
    save("properties_summary.json", summary)
    for obj, s in summary.items():
        print(obj, "properties:", s["property_count"], "calculated:", len(s["calculated_property_names"]),
              "custom:", len(s["custom_property_names"]), "groups:", len(s["group_names"]))
        print(obj, "needed standard properties:", {k: bool(v) for k, v in s["needed_standard_properties"].items()})
