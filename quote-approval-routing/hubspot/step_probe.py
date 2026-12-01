"""Step probe: test the open assumptions with a few nb_probe_* properties, then archive them.

Creates only: the group nb_approval, properties named nb_probe_*, and NB-TEST probe records.
Archives only nb_probe_* properties that this step created. Every request body and the exact reply
or error text goes to hubspot/results/probe_results_run4.json. No personal data is read or saved.
"""

import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
GROUP = {"name": "nb_approval", "label": "Nethbrook approval", "displayOrder": -1}
RECORDS = []          # (label, status, summary) in order, printed at the end

BOOL_OPTIONS = [{"label": "Yes", "value": "true", "displayOrder": 0}, {"label": "No", "value": "false", "displayOrder": 1}]
KIND_OPTIONS = [{"label": "recurring", "value": "recurring", "displayOrder": 0},
                {"label": "one_time", "value": "one_time", "displayOrder": 1}]


def prop(name, label, type_, field_type, **extra):
    body = {"name": name, "label": label, "type": type_, "fieldType": field_type, "groupName": GROUP["name"]}
    body.update(extra)
    return body


def calc(name, type_, formula):
    return prop(name, name, type_, "calculation_equation", calculationFormula=formula)


LI = "nb_probe_v4_li_in"
L2 = "nb_probe_v4_li_in2"
FL = "nb_probe_v4_li_flag"
KD = "nb_probe_v4_li_kind"
# Round 4. Rounds 2 and 3 settled numbers. This round reads what blank text, blank select and blank checkbox
# inputs do inside string(), bool() and is_present(), on records created after the properties exist.
LINE_ITEM_PROPS = [
    prop(LI, "probe line input", "number", "number"),
    prop(L2, "probe line input 2", "number", "number"),
    prop(FL, "probe line flag", "bool", "booleancheckbox", options=BOOL_OPTIONS),
    prop(KD, "probe line kind", "enumeration", "select", options=KIND_OPTIONS),
    calc("nb_probe_v4_li_s11", "number", f"if not is_present({LI}) then 1 else 0"),
    calc("nb_probe_v4_li_s1", "number", f"if string({KD}) = 'recurring' then 1 else 0"),
    calc("nb_probe_v4_li_s2", "number", f"if is_present(string({KD})) then (if string({KD}) = 'recurring' then 1 else 0) else 9"),
    calc("nb_probe_v4_li_s3", "number", f"if is_present({KD}) then 1 else 0"),
    calc("nb_probe_v4_li_s4", "number", f"if bool({FL}) then 1 else 0"),
    calc("nb_probe_v4_li_s5", "number", f"if is_present(bool({FL})) then (if bool({FL}) then 1 else 0) else 9"),
    calc("nb_probe_v4_li_s6", "number", f"if not bool({FL}) then 1 else 0"),
    calc("nb_probe_v4_li_s7", "number", f"if is_present({FL}) then 1 else 0"),
    calc("nb_probe_v4_li_s8", "number", f"if string({KD}) != 'recurring' then 1 else 0"),
    calc("nb_probe_v4_li_s9", "number", f"if is_present(string({KD})) and string({KD}) = 'recurring' then 1 else 0"),
    calc("nb_probe_v4_li_s10", "number", "if string(recurringbillingfrequency) = 'monthly' then 1 else 0"),
    calc("nb_probe_v4_li_s12", "number", f"if not ({LI} > 5) then 1 else 0"),
    calc("nb_probe_v4_li_s15", "string", f"if {LI} > 0 and {L2} > 5 then 'T' else 'F'"),
    calc("nb_probe_v4_li_s16", "number", f"if is_present(recurringbillingfrequency) then 1 else 0"),
]
QI = "nb_probe_v4_q_in"
QUOTE_PROPS = [
    prop(QI, "probe quote input", "number", "number"),
    calc("nb_probe_v4_q_s11", "number", f"if not is_present({QI}) then 1 else 0"),
    calc("nb_probe_v4_q_c1", "number", "if string(hs_currency) = 'USD' then 1 else 0"),
    calc("nb_probe_v4_q_c2", "number", "if is_present(hs_currency) then 1 else 0"),
]
ROLLUP_ATTEMPTS = []   # Round 1: the fieldType enum refuses calculation_rollup, so no body shape can pass.
LINE_RECORDS = {"blank": {},
                "set": {LI: "7", L2: "9", FL: "true", KD: "recurring", "recurringbillingfrequency": "monthly"},
                "other": {LI: "3", FL: "false", KD: "one_time"}}
QUOTE_RECORDS = {"blank": {}}

log = {"requests": []}
created = {"quotes": [], "line_items": []}


def record(label, method, path, body, status, data):
    """Keep the exact error body on failure. On success keep only ids and names (replies hold user IDs)."""
    if status >= 400:
        reply = data
    else:
        reply = {"ok": True, "id": (data or {}).get("id"), "name": (data or {}).get("name")}
    log["requests"].append({"label": label, "method": method, "path": path, "body": body, "status": status, "reply": reply})
    print(f"[{status}] {label}" + ("" if status < 400 else f" -> {json.dumps(data)[:600]}"))
    return status


def make_group(client, obj):
    status, data = client.attempt("POST", f"/crm/v3/properties/{obj}/groups", GROUP)
    record(f"group {obj}", "POST", f"/crm/v3/properties/{obj}/groups", GROUP, status, data)
    return status in (200, 201, 409)


def make_prop(client, obj, body):
    path = f"/crm/v3/properties/{obj}"
    status, data = client.attempt("POST", path, body)
    record(f"create {obj}.{body['name']}", "POST", path, body, status, data)
    if status in (200, 201) or (status == 409 and body["name"].startswith("nb_probe_")):
        created[obj].append(body["name"])       # 409 means an earlier run of this step made it
    return status


def make_record(client, obj, props):
    """Create the record, or update it when a record with that name already exists (earlier run)."""
    field = "hs_title" if obj == "quotes" else "name"
    existing = find_record(client, obj, field, props[field])
    if existing:
        status, data = client.attempt("PATCH", f"/crm/v3/objects/{obj}/{existing}", {"properties": props})
        record(f"update {obj} record {props[field]}", "PATCH", f"/crm/v3/objects/{obj}/{{id}}", props, status, data)
        return existing if status == 200 else None
    status, data = client.attempt("POST", f"/crm/v3/objects/{obj}", {"properties": props})
    record(f"create {obj} record {props[field]}", "POST", f"/crm/v3/objects/{obj}", props, status, data)
    return data["id"] if status in (200, 201) else None


def find_record(client, obj, field, value):
    body = {"filterGroups": [{"filters": [{"propertyName": field, "operator": "EQ", "value": value}]}], "limit": 1}
    status, data = client.attempt("POST", f"/crm/v3/objects/{obj}/search", body)
    return data["results"][0]["id"] if status == 200 and data["results"] else None


def read_back(client, obj, rid, names, sentinel, tries=10, wait=6):
    """Read property values. Calculation can lag, so poll until the sentinel calculation has a value."""
    values = {}
    for _ in range(tries):
        status, data = client.attempt("GET", f"/crm/v3/objects/{obj}/{rid}", params={"properties": ",".join(names)})
        values = (data or {}).get("properties", {}) if status == 200 else {"_status": status, "_error": data}
        if values.get(sentinel) not in (None, ""):
            break
        time.sleep(wait)
    return values


def run(client):
    RESULTS.mkdir(exist_ok=True)
    for obj in ("quotes", "line_items"):
        if not make_group(client, obj):
            print(f"STOP: could not create group on {obj}; see log above")
            finish(client)
            return
    # Inputs first, then calculations in order (a calculation may read an earlier one).
    for body in LINE_ITEM_PROPS:
        make_prop(client, "line_items", body)
    for body in QUOTE_PROPS:
        make_prop(client, "quotes", body)
    for body in ROLLUP_ATTEMPTS:
        make_prop(client, "quotes", body)

    # Records, created after the properties exist so that HubSpot calculates them on create.
    expiry = "2027-12-31"
    quote_ids, line_ids = {}, {}
    for tag, extra in QUOTE_RECORDS.items():
        quote_ids[tag] = make_record(client, "quotes", {"hs_title": f"NB-TEST probe4 {tag}", "hs_expiration_date": expiry, **extra})
    for tag, extra in LINE_RECORDS.items():
        line_ids[tag] = make_record(client, "line_items", {"name": f"NB-TEST probe4 line {tag}", "price": "10",
                                                           "quantity": "1", **extra})

    readings = {}
    line_names = [p["name"] for p in LINE_ITEM_PROPS] + ["recurringbillingfrequency"]
    quote_names = [p["name"] for p in QUOTE_PROPS] + ["hs_currency"]
    for tag, rid in line_ids.items():
        if rid:
            readings[f"line_{tag}"] = read_back(client, "line_items", rid, line_names, "nb_probe_v4_li_s11")
    for tag, rid in quote_ids.items():
        if rid:
            readings[f"quote_{tag}"] = read_back(client, "quotes", rid, quote_names, "nb_probe_v4_q_s11")
    log["readings"] = readings
    log["record_counts"] = {"quotes": sum(1 for v in quote_ids.values() if v), "line_items": sum(1 for v in line_ids.values() if v)}
    for key, values in readings.items():
        print(f"readback {key}: " + json.dumps({k: v for k, v in values.items() if k.startswith("nb_probe") or k.startswith("_") or k in ("hs_currency", "recurringbillingfrequency")}))
    finish(client)


def finish(client):
    """Archive only the nb_probe_* properties this run created, then write the log."""
    log["created"] = created
    archived = []
    for obj, names in created.items():
        for name in reversed(names):       # calculations before the inputs they read
            if not name.startswith("nb_probe_"):
                continue
            status, data = client.attempt("DELETE", f"/crm/v3/properties/{obj}/{name}")
            record(f"archive {obj}.{name}", "DELETE", f"/crm/v3/properties/{obj}/{name}", None, status, data)
            archived.append(f"{obj}.{name}:{status}")
    log["archived"] = archived
    (RESULTS / "probe_results_run4.json").write_text(json.dumps(log, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("saved results/probe_results_run4.json")
