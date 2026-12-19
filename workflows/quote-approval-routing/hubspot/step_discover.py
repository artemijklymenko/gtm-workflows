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
ACCOUNT_KEYS = ["accountType", "timeZone", "companyCurrency", "dataHostingLocation"]          # the portal ID is deliberately not saved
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


EARLIER_GROUP = {"name": "earlier_group_name_withheld", "label": "Earlier group (name withheld)"}


def publishable_group(group):
    """The account still holds the build's earlier property group, which HubSpot lets this build leave in place.

    Its name is withheld in the saved files. Every other group is saved as HubSpot returned it. The earlier group is
    recognised as a custom group whose internal name ends in _approval and is not nb_approval.
    """
    name = str(group.get("name", ""))
    if name.endswith("_approval") and name != "nb_approval":
        return {**clean(group), **EARLIER_GROUP}
    return clean(group)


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


ROLLUP_FIELDS = ("name", "label", "type", "fieldType", "groupName", "calculated", "hubspotDefined", "hasUniqueValue",
                 "formField", "readOnlyValue", "calculationFormula", "externalOptions", "description")


def inspect_rollups(client):
    """Read each expected nb_ru_* property. Read only. Saves discovery/rollups.json and returns the missing names.

    Shows exactly what the API returns about a rollup: the standard definition fields, every key that is not
    one of the standard ones, and the answers of two extra read endpoints. Nothing is guessed: what the API
    does not return is listed under api_exposes_nothing_about.
    """
    spec = json.loads((HERE / "generated" / "property_definitions.json").read_text(encoding="utf-8"))
    expected = [d for d in spec["properties"] if d["kind"] == "rollup"]
    report, missing = {}, []
    for d in expected:
        name = d["name"]
        status, body = try_get(client, f"/crm/v3/properties/quotes/{name}")
        entry = {"expected": {"type": d["type"], "fieldType": d["fieldType"], "groupName": d["groupName"],
                              "source_object": d["rollup"]["source_object"],
                              "source_property": d["rollup"]["source_property"], "function": d["rollup"]["function"]},
                 "v3_status": status}
        if status != 200:
            entry["exists"] = False
            missing.append(name)
        else:
            entry["exists"] = True
            entry["definition"] = {k: body.get(k) for k in ROLLUP_FIELDS if k in body}
            entry["all_keys_returned"] = sorted(body)
            entry["extra_keys"] = {k: body[k] for k in body if k not in ROLLUP_FIELDS
                                   and k not in ("createdAt", "updatedAt", "displayOrder", "options", "archived",
                                                 "showCurrencySymbol", "modificationMetadata", "dataSensitivity",
                                                 "sensitiveDataCategories", "archivedAt", "createdUserId",
                                                 "updatedUserId")}
            # Legacy read endpoint; it sometimes carries more fields. Status is kept either way.
            v2_status, v2_body = try_get(client, f"/properties/v2/quotes/properties/named/{name}")
            entry["v2_status"] = v2_status
            if v2_status == 200 and isinstance(v2_body, dict):
                entry["v2_keys_returned"] = sorted(v2_body)
                entry["v2_extra_keys"] = {k: v2_body[k] for k in v2_body
                                          if k not in body and k not in ("createdUserId", "updatedUserId")}
            else:
                entry["v2_reply"] = str(v2_body)[:200]
            wrong = [k for k in ("type", "fieldType", "groupName") if body.get(k) != d[k]]
            entry["mismatch_against_expected"] = wrong
            print(f"rollup {name}: type={body.get('type')} fieldType={body.get('fieldType')} "
                  f"group={body.get('groupName')} calculated={body.get('calculated')} "
                  f"formula_field={'calculationFormula' in body} v2={v2_status} differs_from_expected={wrong}")
        report[name] = entry
    save("rollups.json", {"rollups": report, "missing": missing,
                          "api_exposes_nothing_about": "see extra_keys and v2_extra_keys per rollup; any of "
                                                       "aggregation, source object, source property not listed there is not exposed"})
    # Does a stray nb_ru_ name exist that is not expected (a wrong name typed in the UI)?
    props = client.get("/crm/v3/properties/quotes")["results"]
    expected_names = {d["name"] for d in expected}
    stray = sorted(p["name"] for p in props if p["name"].startswith("nb_ru") and p["name"] not in expected_names)
    stray += sorted(p["name"] for p in props if p.get("fieldType") == "calculation_rollup" and not p.get("hubspotDefined")
                    and p["name"] not in expected_names)
    print("rollups expected:", len(expected), "found:", len(expected) - len(missing), "missing:", missing,
          "unexpected nb_ru or custom rollup names:", stray)
    return missing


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
        save(f"{obj}_groups.json", [publishable_group(g) for g in groups])
        save(f"{obj}_calculated_properties.json", calculated)
        save(f"{obj}_property_names.json", sorted(by_name))
        needed = {}
        for name in NEEDED[obj]:
            p = by_name.get(name)
            needed[name] = None if p is None else {k: p.get(k) for k in
                                                   ("type", "fieldType", "calculated", "readOnlyValue", "hubspotDefined")}
        summary[obj] = {
            "property_count": len(props),
            "group_names": sorted(publishable_group(g)["name"] for g in groups),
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
    missing = inspect_rollups(client)
    if missing:
        raise SystemExit(f"STOP: rollups missing or misnamed: {missing}")
