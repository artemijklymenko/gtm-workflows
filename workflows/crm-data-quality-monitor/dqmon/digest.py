"""One digest per owner per day: open findings ranked by severity, then by how many downstream builds it breaks, then by age."""
from datetime import date


def describe(state, f):
    obj, rec = f["object"], f["record"]
    try:
        if obj == "deal":
            d = state.deals[rec]
            a = state.accounts.get(d["account_id"], {}).get("name", d["account_id"])
            return f"{rec}, {a}, {d['stage']}, amount {d['amount_eur'] or 'blank'}"
        if obj == "account":
            return f"{rec}, {state.accounts[rec]['name'].strip()}"
        if obj == "contact" and "|" not in rec:
            c = state.contacts[rec]
            return f"{rec}, {c['name']} at {c['account_id'] or 'no account'}"
        if obj == "enrolment":
            e = state.enrol[rec]
            return f"{rec}, contact {e['contact_id']} in {e['sequence']}"
        a, b = rec.split("|")
        tab = state.accounts if obj == "account" else state.contacts
        nm = lambda i: tab[i]["name"].strip()
        return f"{a} ({nm(a)}) and {b} ({nm(b)})"
    except KeyError:
        return rec


def rank_key(row, rules, sev_w, day):
    r = rules[row["rule_id"]]
    age = (day - date.fromisoformat(row["episode_start"])).days
    return (-sev_w[row["severity"]], -len(r["breaks"]), -age, row["finding_id"])


def build(day, ledger, rules, state, cfg):
    """Return {owner: {"lines": [...], "shown": [rows], "hidden": int, "total": int}} and the set of shown finding ids.

    Findings of one rule for one owner collapse into a single line once there are `group_min` of them, so a bulk event
    (a leaver with a hundred accounts) takes one line of the cap. Every finding inside a shown line counts as shown."""
    sev_w, cap, gmin = cfg["severity_weights"], cfg["digest"]["cap"], cfg["digest"]["group_min"]
    by_owner = {}
    for fid_ in sorted(ledger.open_ids):
        by_owner.setdefault(ledger.rows[fid_]["owner"], []).append(ledger.rows[fid_])
    out, shown = {}, set()
    for owner in sorted(by_owner):
        by_rule = {}
        for r in by_owner[owner]:
            by_rule.setdefault(r["rule_id"], []).append(r)
        lines = []
        for rid in sorted(by_rule):
            rows = sorted(by_rule[rid], key=lambda r: rank_key(r, rules, sev_w, day))
            if len(rows) >= gmin:
                lines.append({"rows": rows, "group": True, "key": rank_key(rows[0], rules, sev_w, day)})
            else:
                lines += [{"rows": [r], "group": False, "key": rank_key(r, rules, sev_w, day)} for r in rows]
        lines.sort(key=lambda l: l["key"])
        kept = lines[:cap]
        members = [r for l in kept for r in l["rows"]]
        out[owner] = {"lines": kept, "shown": members, "hidden": len(by_owner[owner]) - len(members), "total": len(by_owner[owner])}
        shown.update(r["finding_id"] for r in members)
    return out, shown


def render(day, owner, name, entry, rules, state, group_min=8):
    L = [f"# Data quality digest for {name} ({owner}), {day.isoformat()}", "",
         f"{entry['total']} open finding(s) in {len(entry['lines'])} line(s). Lines are ranked by severity, then by how many other builds the problem breaks, then by age. "
         f"Findings of one rule are grouped when there are {group_min} or more.", ""]
    for i, line in enumerate(entry["lines"], 1):
        rows = line["rows"]
        f = rows[0]
        r = rules[f["rule_id"]]
        blocks = "; ".join(b["build"] for b in r["breaks"])
        age = (day - date.fromisoformat(min(x["episode_start"] for x in rows))).days + 1
        if line["group"]:
            ids = ", ".join(x["record"] for x in rows[:5])
            L += [f"{i}. [{f['severity']}] {f['rule_id']}: {len(rows)} records, for example {ids}",
                  f"   - Problem: {r['description']}", f"   - Fix: {r['fix']} Work through the list in bulk.",
                  f"   - Breaks: {blocks}. Oldest open for {age} day(s)."]
        else:
            L += [f"{i}. [{f['severity']}] {f['rule_id']}: {describe(state, f)}",
                  f"   - Problem: {f['detail']}", f"   - Fix: {r['fix']}", f"   - Breaks: {blocks}. Open for {age} day(s)."]
    if entry["hidden"]:
        L += ["", f"{entry['hidden']} more finding(s) are not listed. They appear as the list above is cleared."]
    return "\n".join(L) + "\n"
