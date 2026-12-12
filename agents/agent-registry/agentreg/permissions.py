"""Permissions matrix: agents against systems, read or write, with the approval type of each write."""


def classify(target, systems):
    """The system a tool touches: the first entry in the policy whose keyword appears in the target text."""
    t = str(target).lower()
    for s in systems:
        if any(k.lower() in t for k in s["keywords"]):
            return s["name"]
    return "Other"


def agent_access(raw, systems):
    """{system: {'read': [tool names], 'write': {approval: [tool names]}}} for one manifest."""
    out = {}
    for tool in raw.get("tools") or []:
        if not isinstance(tool, dict):
            continue
        cell = out.setdefault(classify(tool.get("target", ""), systems), {"read": [], "write": {}})
        if tool.get("kind") == "read":
            cell["read"].append(tool.get("name"))
        elif tool.get("kind") == "write":
            cell["write"].setdefault(tool.get("approval"), []).append(tool.get("name"))
    return out


def cell_text(cell):
    if not cell:
        return "none"
    parts = []
    if cell["read"]:
        parts.append("read")
    for approval in sorted(cell["write"]):
        parts.append(f"write ({approval})")
    return ", ".join(parts)


def matrix(evs, systems):
    """(system names in use, rows). Each row: agent, access dict, text per system."""
    rows = [{"agent": e["name"], "access": agent_access(e["raw"], systems)} for e in evs]
    used = sorted({s for r in rows for s in r["access"]}, key=lambda s: ([x["name"] for x in systems] + ["Other"]).index(s))
    for r in rows:
        r["cells"] = {s: cell_text(r["access"].get(s)) for s in used}
    return used, rows
