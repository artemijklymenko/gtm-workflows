"""Step create_properties: create or update the group and the nb_ properties in the sandbox.

Idempotent. Touches only the group nb_approval and properties whose names start with nb_. An update that changes a property's
group, label or description sends only the changed fields. A rollup that exists gets a group-only update.
Creates in dependency order. A calculated property is created only when every nb_ property its formula
reads already exists (rollups cannot be created through the API, so the quote calculations wait for them).
Writes state/properties.json and results/create_properties.json, and results/ROLLUPS_TO_CREATE_IN_UI.md.
"""

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFINITIONS = HERE / "generated" / "property_definitions.json"
STATE = HERE / "state"
RESULTS = HERE / "results"
COMPARE_KEYS = ("label", "type", "fieldType", "groupName", "calculationFormula", "description")
BOOL_OPTIONS = [{"label": "Yes", "value": "true", "displayOrder": 0}, {"label": "No", "value": "false", "displayOrder": 1}]
AGGREGATION = {"sum": "Sum", "min": "Minimum", "max": "Maximum"}
log = []
SENT = {}            # "object.name" -> sha256 of the formula last sent, kept in state/properties.json


def api_body(definition):
    """The request body for one property. Select options become label and value objects."""
    body = {key: definition[key] for key in ("name", "label", "type", "fieldType", "groupName")}
    if definition.get("description"):
        body["description"] = definition["description"]
    if definition["kind"] == "calculated":
        body["calculationFormula"] = definition["calculationFormula"]
    options = definition.get("options")
    if options:
        body["options"] = [{"label": name, "value": name, "displayOrder": index} for index, name in enumerate(options)]
    elif definition["fieldType"] == "booleancheckbox":
        body["options"] = BOOL_OPTIONS
    return body


def needs(definition):
    """The nb_ property names that a formula reads."""
    return sorted(set(re.findall(r"\bnb_[a-z0-9_]+\b", definition.get("calculationFormula", ""))) - {definition["name"]})


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def record(label, status, data=None, **extra):
    entry = {"label": label, "status": status, **extra}
    if status >= 400:
        entry["reply"] = data
    log.append(entry)
    print(f"[{status}] {label}" + ("" if status < 400 else f" -> {json.dumps(data)[:500]}"))


def ensure_group(client, group, object_type):
    status, data = client.attempt("GET", f"/crm/v3/properties/{object_type}/groups/{group['name']}")
    if status == 200:
        record(f"group {object_type}.{group['name']} exists", 200)
        return True
    body = {"name": group["name"], "label": group["label"], "displayOrder": -1}
    status, data = client.attempt("POST", f"/crm/v3/properties/{object_type}/groups", body)
    record(f"create group {object_type}.{group['name']}", status, data)
    return status in (200, 201)


def ensure_property(client, definition):
    """Create, update or leave alone. Returns 'created', 'updated', 'unchanged' or 'failed:<why>'."""
    name, object_type = definition["name"], definition["objectType"]
    if not name.startswith("nb_"):
        return "failed:name does not start with nb_"                      # safety: never touch anything else
    body = api_body(definition)
    status, current = client.attempt("GET", f"/crm/v3/properties/{object_type}/{name}")
    if status == 404:
        status, data = client.attempt("POST", f"/crm/v3/properties/{object_type}", body)
        record(f"create {object_type}.{name}", status, data)
        if status in (200, 201) and body.get("calculationFormula"):
            SENT[f"{object_type}.{name}"] = sha(body["calculationFormula"])
        return "created" if status in (200, 201) else f"failed:{status}"
    if status != 200:
        record(f"read {object_type}.{name}", status, current)
        return f"failed:read {status}"
    if current.get("type") != body["type"] or current.get("fieldType") != body["fieldType"]:
        record(f"type differs {object_type}.{name}", 409, {"have": [current.get("type"), current.get("fieldType")],
                                                           "want": [body["type"], body["fieldType"]]})
        return "failed:type differs"
    differences = {k: body[k] for k in COMPARE_KEYS if k in body and current.get(k, "") != body[k]
                   and not (k == "description" and not current.get(k) and not body[k])}
    # HubSpot stores a formula in its own text form, so an exact match is rare. A formula counts as unchanged
    # when the hash of what was sent last time (state file) equals the hash of what would be sent now.
    # The same holds when other fields differ too (a group move, a new label): the formula is then left out of the update.
    if "calculationFormula" in differences and SENT.get(f"{object_type}.{name}") == sha(body["calculationFormula"]):
        del differences["calculationFormula"]
    if not differences:
        record(f"unchanged {object_type}.{name}", 200)
        return "unchanged"
    patch = {k: v for k, v in differences.items() if k not in ("type", "fieldType")}
    status, data = client.attempt("PATCH", f"/crm/v3/properties/{object_type}/{name}", patch)
    extra = {}
    if "calculationFormula" in patch:
        extra = {"sent_formula": patch["calculationFormula"][:400], "stored_formula": str(current.get("calculationFormula"))[:400]}
    record(f"update {object_type}.{name} ({', '.join(patch)})", status, data, **extra)
    if status == 200 and "calculationFormula" in patch:
        SENT[f"{object_type}.{name}"] = sha(patch["calculationFormula"])
    return "updated" if status == 200 else f"failed:{status}"


def ensure_rollup_group(client, definition):
    """A rollup that exists is never created or redefined here. Only its group is brought in line.

    The update sends the group name and nothing else. If HubSpot refuses, the exact reply is recorded and the
    rollup stays where it is. Returns 'unchanged', 'moved' or 'failed:<status>'.
    """
    name, object_type = definition["name"], definition["objectType"]
    if not name.startswith("nb_"):
        return "failed:name does not start with nb_"
    status, current = client.attempt("GET", f"/crm/v3/properties/{object_type}/{name}")
    if status != 200:
        record(f"read rollup {object_type}.{name}", status, current)
        return f"failed:read {status}"
    if current.get("groupName") == definition["groupName"]:
        record(f"unchanged rollup {object_type}.{name}", 200)
        return "unchanged"
    status, data = client.attempt("PATCH", f"/crm/v3/properties/{object_type}/{name}", {"groupName": definition["groupName"]})
    record(f"update rollup {object_type}.{name} (groupName)", status, data)
    return "moved" if status == 200 else f"failed:{status}"


def write_rollup_instructions(rollups, blocked):
    lines = [
        "# Rollups to create in the HubSpot UI",
        "",
        "The properties API refuses rollups: the `fieldType` enum does not include `calculation_rollup`",
        "(probe round 1, `probe_results_run1.json`). These 10 rollups must be created by hand in the developer",
        "test account (portal 000000000). Settings, Properties, Quotes, Create property, Field type: Rollup.",
        "Each one is on the quote object, rolls up the associated line items, uses no filter, and is placed in the",
        "group `nb_approval`. The internal name must match exactly, because the quote formulas read it.",
        "Not verified: whether the UI lets you set the internal name. If it derives the name from the label,",
        "check the name after saving and tell the build owner if it differs.",
        "",
        "| Object | Internal name | Label | Aggregation | Source object | Source property |",
        "|---|---|---|---|---|---|",
    ]
    for r in rollups:
        spec = r["rollup"]
        lines.append(f"| Quotes | `{r['name']}` | {r['label']} | {AGGREGATION[spec['function']]} | Line items | "
                     f"`{spec['source_property']}` |")
    lines += ["", "Run the step `create_properties` again after that. It then creates the quote calculations below.", "",
              f"Quote calculations waiting for them ({len(blocked)}):", ""]
    for name, missing in blocked:
        lines.append(f"- `{name}` needs {', '.join(f'`{m}`' for m in missing)}")
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "ROLLUPS_TO_CREATE_IN_UI.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(client):
    spec = json.loads(DEFINITIONS.read_text(encoding="utf-8"))
    group, definitions = spec["group"], spec["properties"]
    for object_type in ("quotes", "line_items"):
        if not ensure_group(client, group, object_type):
            raise SystemExit(f"STOP: group missing on {object_type}")

    previous = STATE / "properties.json"
    if previous.exists():
        SENT.update(json.loads(previous.read_text(encoding="utf-8")).get("sent_formula_sha", {}))
    existing = set()                                   # names of nb_ properties that exist, as "object.name"
    for object_type in ("quotes", "line_items"):
        reply = client.get(f"/crm/v3/properties/{object_type}")
        existing |= {f"{object_type}.{p['name']}" for p in reply["results"] if p["name"].startswith("nb_")}

    outcome = {}
    pending = [d for d in definitions if d["kind"] != "rollup"]
    rollups = [d for d in definitions if d["kind"] == "rollup"]
    for rollup in rollups:                             # rollups: never created here; an existing one only has its group checked
        key = f"{rollup['objectType']}.{rollup['name']}"
        outcome[key] = ensure_rollup_group(client, rollup) if key in existing else "missing (UI)"
    progress = True
    while pending and progress:
        progress, waiting = False, []
        for definition in pending:
            # every nb_ name a formula reads is on the same object, or a rollup on the quote
            missing = [n for n in needs(definition) if f"{definition['objectType']}.{n}" not in existing]
            if missing:
                waiting.append(definition)
                continue
            result = ensure_property(client, definition)
            outcome[f"{definition['objectType']}.{definition['name']}"] = result
            if not result.startswith("failed"):
                existing.add(f"{definition['objectType']}.{definition['name']}")
                progress = True
            else:
                waiting.append(definition)
                outcome[f"{definition['objectType']}.{definition['name']}"] = result
        failed_now = {k for k, v in outcome.items() if v.startswith("failed")}
        pending = [d for d in waiting if f"{d['objectType']}.{d['name']}" not in failed_now]
    blocked = []
    for definition in pending:
        missing = [n for n in needs(definition) if f"{definition['objectType']}.{n}" not in existing]
        outcome[f"{definition['objectType']}.{definition['name']}"] = "waiting for " + ", ".join(missing)
        blocked.append((definition["name"], missing))

    by_kind = {}
    for definition in definitions:
        key = f"{definition['objectType']}.{definition['name']}"
        by_kind.setdefault((definition["objectType"], definition["kind"]), []).append(key)
    summary = {}
    for (object_type, kind), keys in sorted(by_kind.items()):
        present = [k for k in keys if k in existing]
        summary[f"{object_type} {kind}"] = {"defined": len(keys), "exist": len(present)}
    STATE.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    (STATE / "properties.json").write_text(json.dumps({"group": group["name"], "summary": summary, "outcome": outcome,
                                                       "sent_formula_sha": SENT, "exist": sorted(existing)}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (RESULTS / "create_properties.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    write_rollup_instructions(rollups, blocked)
    for key, value in summary.items():
        print(f"{key}: {value['exist']} of {value['defined']} exist")
    counts = {word: sum(1 for v in outcome.values() if v == word) for word in ("created", "updated", "moved", "unchanged")}
    print("creates:", counts["created"], "updates:", counts["updated"] + counts["moved"],
          f"(properties updated {counts['updated']}, rollups moved {counts['moved']}, unchanged {counts['unchanged']})")
    print("blocked quote calculations:", len(blocked))
    failures = {k: v for k, v in outcome.items() if v.startswith("failed")}
    print("failures:", failures if failures else "none")
