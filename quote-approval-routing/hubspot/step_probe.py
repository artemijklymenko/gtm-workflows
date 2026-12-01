"""Step probe: test the open assumptions with a few nb_probe_v2_* properties, then archive them.

Creates only: the group nb_approval, properties named nb_probe_v2_*, and NB-TEST probe records.
Archives only nb_probe_v2_* properties that this step created. Every request body and the exact reply
or error text goes to hubspot/results/probe_results_run2.json. No personal data is read or saved.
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


LI = "nb_probe_v2_li_in"
# Round 2. Round 1 showed that `endif` after an `else` does not parse (see results/probe_results_run1.json).
# An `if` with an `else` has no `endif`. Nested `if` is tested with and without parentheses.
LINE_ITEM_PROPS = [
    prop(LI, "probe line input", "number", "number"),
    prop("nb_probe_v2_li_flag", "probe line flag", "bool", "booleancheckbox", options=BOOL_OPTIONS),
    prop("nb_probe_v2_li_kind", "probe line kind", "enumeration", "select", options=KIND_OPTIONS),
    calc("nb_probe_v2_li_c_if", "string", f"if {LI} > 5 then 'big' else 'small'"),
    calc("nb_probe_v2_li_c_elseif", "string", f"if {LI} > 5 then 'big' elseif {LI} > 0 then 'small' else 'other'"),
    calc("nb_probe_v2_li_c_present", "number", f"if is_present({LI}) then 1 else 0"),
    calc("nb_probe_v2_li_c_blankgt", "string", f"if {LI} > 5 then 'big' else 'else_branch'"),
    calc("nb_probe_v2_li_c_blanklt", "string", f"if {LI} < 5 then 'lt' else 'else_branch'"),
    calc("nb_probe_v2_li_c_blanknot", "string", f"if not is_present({LI}) then 'blank' else 'set'"),
    calc("nb_probe_v2_li_c_blankand", "string", f"if {LI} > 0 and {LI} < 10 then 'in' else 'out'"),
    calc("nb_probe_v2_li_c_blankor", "string", f"if {LI} > 5 or {LI} < 0 then 'x' else 'y'"),
    calc("nb_probe_v2_li_c_blankeq", "string", f"if {LI} = 0 then 'zero' else 'nonzero'"),
    calc("nb_probe_v2_li_c_blankne", "string", f"if {LI} != 0 then 'nonzero' else 'zero_or_blank'"),
    calc("nb_probe_v2_li_c_wrap", "number", f"(if is_present({LI}) then {LI} else 0) + 1"),
    calc("nb_probe_v2_li_c_bool", "number", "if bool(nb_probe_v2_li_flag) then 1 else 0"),
    calc("nb_probe_v2_li_c_streq", "number", "if string(nb_probe_v2_li_kind) = 'recurring' then 1 else 0"),
    calc("nb_probe_v2_li_c_equals", "number", "if string(nb_probe_v2_li_kind) equals 'recurring' then 1 else 0"),
    calc("nb_probe_v2_li_c_nestparen", "string", f"if {LI} > 5 then (if {LI} > 100 then 'huge' else 'big') else 'small'"),
    calc("nb_probe_v2_li_c_nestbare", "string", f"if {LI} > 5 then if {LI} > 100 then 'huge' else 'big' else 'small'"),
    calc("nb_probe_v2_li_c_noelse", "string", f"if {LI} > 5 then 'big' endif"),
    calc("nb_probe_v2_li_c_native", "number", "if is_present(hs_discount_percentage) then hs_discount_percentage else 0"),
    calc("nb_probe_v2_li_c_freq", "number", "if string(recurringbillingfrequency) = 'monthly' then 1 else 0"),
]
QI = "nb_probe_v2_q_in"
QUOTE_PROPS = [
    prop(QI, "probe quote input", "number", "number"),
    calc("nb_probe_v2_q_c_blankgt", "string", f"if {QI} > 5 then 'big' else 'else_branch'"),
    calc("nb_probe_v2_q_c_blanknot", "string", f"if not is_present({QI}) then 'blank' else 'set'"),
    calc("nb_probe_v2_q_c_nestparen", "string",
         f"if {QI} > 5 then 'a' elseif {QI} = 0 and is_present({QI}) then (if {QI} = 0 then 'zero' else 'x') "
         f"else 'deal_desk'"),
    calc("nb_probe_v2_q_c_nestbare", "string",
         f"if {QI} > 5 then 'a' elseif {QI} = 0 and is_present({QI}) then if {QI} = 0 then 'zero' else 'x' "
         f"else 'deal_desk'"),
    calc("nb_probe_v2_q_c_round", "number", f"round_nearest({QI} / 3, 2)"),
]
ROLLUP_ATTEMPTS = []   # Round 1: the fieldType enum refuses calculation_rollup, so no body shape can pass.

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

    # Records: quotes and line items, to see how a blank input behaves.
    expiry = "2027-12-31"
    quote_ids, line_ids = {}, {}
    for tag, value in (("blank", None), ("set7", "7"), ("zero", "0")):
        title = f"NB-TEST probe {tag}"
        qprops = {"hs_title": title, "hs_expiration_date": expiry}
        if value is not None:
            qprops[QI] = value
        quote_ids[tag] = make_record(client, "quotes", qprops)
        lprops = {"name": f"NB-TEST probe line {tag}", "price": "10", "quantity": "1"}
        if value is not None:
            lprops.update({LI: value, "nb_probe_v2_li_flag": "true", "nb_probe_v2_li_kind": "recurring",
                           "recurringbillingfrequency": "monthly"})
        line_ids[tag] = make_record(client, "line_items", lprops)

    readings = {}
    line_names = [p["name"] for p in LINE_ITEM_PROPS] + ["price", "quantity", "hs_discount_percentage"]
    quote_names = [p["name"] for p in QUOTE_PROPS]
    for tag, rid in line_ids.items():
        if rid:
            readings[f"line_{tag}"] = read_back(client, "line_items", rid, line_names, "nb_probe_v2_li_c_present")
    for tag, rid in quote_ids.items():
        if rid:
            readings[f"quote_{tag}"] = read_back(client, "quotes", rid, quote_names, "nb_probe_v2_q_c_blanknot")
    log["readings"] = readings
    log["record_counts"] = {"quotes": sum(1 for v in quote_ids.values() if v), "line_items": sum(1 for v in line_ids.values() if v)}
    for key, values in readings.items():
        print(f"readback {key}: " + json.dumps({k: v for k, v in values.items() if k.startswith("nb_probe") or k.startswith("_")}))
    finish(client)


def finish(client):
    """Archive only the nb_probe_v2_* properties this run created, then write the log."""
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
    (RESULTS / "probe_results_run2.json").write_text(json.dumps(log, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("saved results/probe_results_run2.json")
