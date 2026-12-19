"""Markdown map per account, with a mermaid org chart."""
from agentkit.guard import clean_text

from .taxonomy import ROLE_LABELS

FILL = {"budget_owner": "#F3D9A4", "problem_owner": "#BFD7EA", "user": "#DCE8F2", "technical_evaluator": "#D5E8D4", "procurement_legal": "#E6D4EA",
        "executive_sponsor": "#F7C6B8", "executive_assistant": "#E5E5E5", "not_relevant": "#FFFFFF", "unclear": "#FFF3B0"}


def _label(p):
    title = clean_text(p["title"], 40).replace('"', "'") or "no title"
    return f'{p["contact_id"]}<br/>{p["name"]}<br/>{title}<br/><b>{ROLE_LABELS[p["cls"]["role"]]}</b>'


def mermaid(amap):
    lines = ["flowchart TD"]
    for cid, p in sorted(amap["nodes"].items()):
        lines.append(f'  {cid}["{_label(p)}"]:::{p["cls"]["role"]}')
    for cid, e in sorted(amap["parent"].items()):
        mark = "-.->" if e["kind"] == "inferred" else "-->"
        tag = []
        if e["assist"]:
            tag.append("assistant")
        if e["kind"] == "inferred":
            tag.append("inferred" + (", ambiguous" if e["ambiguous"] else ""))
        text = f"|{', '.join(tag)}|" if tag else ""
        lines.append(f"  {e['parent']} {mark}{text} {cid}")
    for role, fill in FILL.items():
        lines.append(f"  classDef {role} fill:{fill},stroke:#2F5D8A,color:#1b1b1b")
    return "\n".join(lines)


def render_map(account, amap, cov, steps, skipped, outcomes, removed_counts, cfg, flags, backend_note=""):
    needs = cov["needs"]
    out = [f"# {account['name']} ({account['account_id']})", "",
           f"Segment {account['segment_id']}. {account['country']}. {account['employees']} employees. Account executive {account['owner_ae_id']}.",
           f"Directory after cleaning: {cov['contacts']} contacts, {cov['relevant_contacts']} in a purchase role.", "",
           *([f"> {backend_note}", ""] if backend_note else []),
           "## Org chart", "", "Solid lines are reporting lines given by the directory. Dashed lines are inferred from seniority and function and may be wrong.", "",
           "```mermaid", mermaid(amap), "```", "", "Role key: " + ", ".join(ROLE_LABELS[r] for r in FILL) + ".", ""]
    if amap["unplaced"]:
        out += [f"Not placed under anyone (function unknown or role unclear): {', '.join(amap['unplaced'])}.", ""]
    out += ["## Coverage", "", "| Role needed | Status |", "| --- | --- |"]
    for r in needs:
        status = "found" if r in cov["found"] else f"covered by {cov['substituted'][r].replace('_', ' ')}" if r in cov["substituted"] else "missing"
        out.append(f"| {ROLE_LABELS[r]} | {status} |")
    out.append("")
    if cov["missing"]:
        out.append("Gap: no " + ", no ".join(ROLE_LABELS[r].lower() + " contact found" for r in cov["missing"]) + ".")
    if cov["single_threaded"]:
        out.append("Single thread: every contact in a purchase role sits in one function. One departure ends access.")
    if not cov["missing"] and not cov["single_threaded"]:
        out.append("No gap against the committee for this segment.")
    out += ["", "## Entry plan", ""]
    if steps:
        out += ["| Step | Date | Contact | Role | Why |", "| --- | --- | --- | --- | --- |"]
        for s in steps:
            out.append(f"| {s['seq']} | {s['planned_date']} | {s['contact_id']}{' (assistant)' if s['via_assistant'] else ''} | {ROLE_LABELS[s['target_role']]} | {s['reason']} |")
    else:
        out.append("No plan: no contact in a purchase role.")
    for k in skipped:
        out.append(f"\nSkipped: {k['reason']}.")
    sigs = [o for o in outcomes]
    if sigs:
        out += ["", "## Signals", "", "| Signal | Outcome | Reason |", "| --- | --- | --- |"]
        out += [f"| {o['signal_id']} | {o['status']} | {o['reason'] or 'next touch proposed'} |" for o in sigs]
    out += ["", "## Notes", ""]
    notes = [f"Removed before mapping: {removed_counts}." if removed_counts else "Nothing was removed before mapping."]
    notes += amap["notes"]
    notes += [f"Ignored reporting line for {c}: {why}." for c, why in amap["ignored_given"]]
    notes += flags
    out += [f"- {n}" for n in notes]
    return "\n".join(out) + "\n"
