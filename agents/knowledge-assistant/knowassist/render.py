"""Lay out the weekly note as markdown from its structured payload. The payload, not the markdown, is what the editor approves."""
from .notes import PARTS

LABELS = {"shipped": "Shipped", "who_for": "Who it is for", "how_to_raise": "How to raise it", "does_not_do": "What it does not do"}


def _customer_line(c):
    base = f"Customer {c['customer_id']}, {c['name']} ({c['tier'] or 'tier unknown'}), asked for it on {c['requested_date']} ({c['request_id']}, {c['request_stage']})."
    if not c["eligible"]:
        base += f" {c['tier']} does not include it, so this is an upgrade conversation."
    return base


def _deal_line(d):
    return f"Deal {d['deal_id']}, {d['name']}, {d['stage']}, {d['amount_eur']:,} EUR, {d['tier']}."


def render_note(payload):
    lines = [f"# {payload['title']}", "", f"Status: {payload['status']}. For the sales team, internal only.", "",
             "Every statement cites the document passage it came from. Matched accounts come from the shared data, by rule.", ""]
    for n, item in enumerate(payload["items"], start=1):
        ch, note = item["change"], item["note"]
        lines += [f"## {n}. {ch['title']} ({ch['date']})", ""]
        for part in PARTS:
            p = note[part]
            lines.append(f"- {LABELS[part]}: {p['text']} [{p['cite']}]")
        if ch.get("requirement"):
            lines.append(f"- Needs: {ch['requirement']}.")
        if item["problems"]:
            lines.append(f"- Editor, please check: {'; '.join(item['problems'])}.")
        lines.append("")
    lines += ["## Accounts by owner", ""]
    owners = {}
    for item in payload["items"]:
        for owner, m in item["owners"].items():
            owners.setdefault(owner, []).append((item["change"], m))
    if not owners:
        lines += ["No customer requests or open deals matched this week's changes.", ""]
    for owner in sorted(owners):
        lines += [f"### {payload['owner_names'].get(owner, owner)} ({owner})", ""]
        for ch, m in owners[owner]:
            if not m["customers"] and not m["deals"]:
                continue
            lines.append(f"{ch['title']}:")
            lines += [f"- {_customer_line(c)}" for c in m["customers"]]
            lines += [f"- {_deal_line(d)}" for d in m["deals"]]
            lines.append("")
    if payload.get("skipped"):
        lines += [f"Matching was skipped: {payload['skipped']}", ""]
    return "\n".join(lines).rstrip() + "\n"
