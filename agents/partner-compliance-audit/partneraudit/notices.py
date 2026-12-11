"""Assembles a notice to a partner from the rulebook wording and the evidence. Third person, English.

Nothing here sends anything. The text becomes the payload of a proposal that a person approves.
"""


def _items(findings, rules):
    lines = []
    for i, f in enumerate(findings, 1):
        r = rules[f["rule_id"]]
        again = f.get("status") == "persisting"
        lines += [f"## {i}. {r['name']} (rule {r['id']}, severity {r['severity']})", "", f"Page: {f['page']}", f"Wording found: \"{f['quote']}\"", "",
                  f"Rule: {r['description']}", "", f"Why the rule exists: {r['reason']}", "", f"Requested change: {r['remedy']}", ""]
        if again:
            lines += [f"This item was first raised in {f['first_month']} and is still open. It is a second notice.", ""]
    return lines


def render_notice(partner, month, findings, rulebook):
    """`partner` is a partners.csv row. `findings` is a list of finding dicts, already sorted."""
    rules = {r["id"]: r for r in rulebook["content_rules"]}
    n = len(findings)
    head = [f"# Content review notice: {partner['partner_id']}", "", f"Review month: {month}", f"Partner: {partner['label']}", "",
            f"Nethbrook checks what partners publish about the product once a month. The check for {month} found {n} item{'s' if n != 1 else ''} on the partner's pages that "
            f"{'need' if n != 1 else 'needs'} a change. Each item names the page, the rule, the wording found and the change asked for.", ""]
    tail = ["The partner is asked to make the changes and reply to the partner manager within 14 days. If the partner believes an item is wrong, the reply should say why and the item will be reviewed again.", ""]
    return "\n".join(head + _items(findings, rules) + tail).rstrip() + "\n"
