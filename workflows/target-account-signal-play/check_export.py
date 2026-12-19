"""Check the cleaned n8n export: it must import cleanly and carry nothing from the account it came from.

    python workflows/target-account-signal-play/check_export.py

Prints one line per check and exits with 1 if any fails. It reads workflow.json and writes nothing.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPORT = HERE / "workflow.json"

# The only outside addresses the workflow may call: the two data providers' public API endpoints.
ALLOWED_URLS = {"https://api.exa.ai/search", "https://api.apollo.io/api/v1/mixed_people/search"}
TRIGGERS = {"n8n-nodes-base.webhook", "n8n-nodes-base.scheduleTrigger"}
STICKY = "n8n-nodes-base.stickyNote"


def load() -> dict:
    return json.loads(EXPORT.read_text(encoding="utf-8"))


def problems(wf: dict) -> list[str]:
    """Every reason the export is not safe to publish or would not import as drawn."""
    found: list[str] = []
    text = json.dumps(wf)
    for key in ("id", "versionId"):
        if key in wf:
            found.append(f"top-level '{key}' is present")
    if wf.get("meta", {}).get("instanceId"):
        found.append("meta.instanceId is present")
    if wf.get("pinData"):
        found.append("pinned data is present")
    if wf.get("active"):
        found.append("the workflow is marked active")
    names = [n["name"] for n in wf["nodes"]]
    if len(names) != len(set(names)):
        found.append("two nodes share a name")
    for node in wf["nodes"]:
        if "webhookId" in node:
            found.append(f"{node['name']}: webhookId is present")
        if "credentials" in node:
            found.append(f"{node['name']}: a credentials block is present")
        if node["type"].endswith(".dataTable") and node["parameters"]["dataTableId"].get("value"):
            found.append(f"{node['name']}: a data table id is present")
    for url in set(re.findall(r"https?://[^\s\"'\\]+", text)) - ALLOWED_URLS:
        found.append(f"unexpected address: {url}")
    if re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text):
        found.append("an email address is present")
    for source, kinds in wf["connections"].items():
        if source not in names:
            found.append(f"connection from a node that does not exist: {source}")
        for outputs in kinds.values():
            for targets in outputs:
                for target in targets or []:
                    if target["node"] not in names:
                        found.append(f"{source} connects to a node that does not exist: {target['node']}")
    return found


def unreachable(wf: dict) -> list[str]:
    """Nodes no trigger leads to. Model and parser sub-nodes count as reached through the agent they feed."""
    forward: dict[str, set[str]] = {}
    feeds: dict[str, set[str]] = {}
    for source, kinds in wf["connections"].items():
        for kind, outputs in kinds.items():
            for targets in outputs:
                for target in targets or []:
                    (forward if kind == "main" else feeds).setdefault(source if kind == "main" else target["node"], set()).add(
                        target["node"] if kind == "main" else source
                    )
    seen: set[str] = set()
    todo = [n["name"] for n in wf["nodes"] if n["type"] in TRIGGERS]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo += list(forward.get(name, ())) + list(feeds.get(name, ()))
    return sorted(n["name"] for n in wf["nodes"] if n["type"] != STICKY and n["name"] not in seen)


def summary(wf: dict) -> dict:
    nodes = [n for n in wf["nodes"] if n["type"] != STICKY]
    return {
        "nodes": len(nodes),
        "notes": len(wf["nodes"]) - len(nodes),
        "triggers": sum(n["type"] in TRIGGERS for n in nodes),
        "code_nodes": sum(n["type"].endswith(".code") for n in nodes),
        "connections": sum(len(t or []) for kinds in wf["connections"].values() for outs in kinds.values() for t in outs),
    }


def main() -> int:
    wf = load()
    found = problems(wf) + [f"no trigger leads to: {name}" for name in unreachable(wf)]
    s = summary(wf)
    print(f"export: {s['nodes']} nodes, {s['notes']} notes, {s['triggers']} triggers, {s['code_nodes']} code nodes, {s['connections']} connections")
    for line in found:
        print(f"problem: {line}")
    print("export: clean" if not found else f"export: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
