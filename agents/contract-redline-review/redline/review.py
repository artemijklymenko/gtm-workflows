"""Write the one-page review for each contract and the CSV rows for the whole run."""
import csv
from pathlib import Path

NOT_LEGAL_ADVICE = ("Not legal advice. This page matches each change in the returned contract to a written playbook. "
                    "It gives no legal opinion and writes no contract language of its own. Every suggested reply is playbook text.")
OUTCOME_LABEL = {"standard": "Routine, matches the standard position", "fallback": "Pre-approved fallback available",
                 "needs_approval": "Needs an approver before any reply", "never_accepted": "Not acceptable under the playbook",
                 "cannot_tell": "Could not be placed in the playbook"}
CHANGE_COLUMNS = ["deal_id", "change_id", "clause_id", "clause_heading", "kind", "outcome", "approver", "position_id", "source", "model_ok",
                  "flagged", "before", "after", "quote", "reasons"]
ESCALATION_COLUMNS = ["approver", "deal_id", "deal_value_eur", "deal_owner", "customer_country", "change_id", "clause_heading", "outcome", "position_id", "why"]


def summary_line(changes, cosmetic_total):
    n = len(changes)
    if n == 0:
        base = "No substantive changes"
    else:
        routine = sum(1 for c in changes if c["outcome"] == "standard")
        fb = sum(1 for c in changes if c["outcome"] == "fallback")
        parts = []
        if routine:
            parts.append(f"{routine} routine")
        if fb:
            parts.append(f"{fb} fallback available")
        for who in ("Legal", "Finance", "Security"):
            k = sum(1 for c in changes if c["outcome"] in ("needs_approval", "never_accepted", "cannot_tell") and c["approver"] == who)
            if k:
                parts.append(f"{k} for {who}")
        base = f"{n} change{'s' if n != 1 else ''}: " + ", ".join(parts)
    return base + (f". {cosmetic_total} cosmetic edit{'s' if cosmetic_total != 1 else ''} set aside." if cosmetic_total else ".")


def _quote(text):
    return "> " + (text.strip().replace("\n", " ") if text.strip() else "(nothing)")


def render_review(rv):
    deal, changes = rv["deal"], rv["changes"]
    cos_total = sum(rv["cosmetic"].values())
    lines = [f"# Contract review: {deal['deal_id']} ({deal['account']})", "", NOT_LEGAL_ADVICE, "",
             f"**Summary:** {summary_line(changes, cos_total)}", "",
             f"- Deal value: EUR {deal['amount_eur']:,}. Customer country: {deal['country']}. Deal owner: {deal['owner']}.",
             f"- Clauses read: {rv['clauses_read']}. Clauses matched to the template: {rv['clauses_matched']}. Added: {rv['clauses_added']}. Deleted: {rv['clauses_deleted']}."]
    if rv["cosmetic"]:
        lines.append("- Cosmetic edits set aside: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(rv["cosmetic"].items())) + ".")
    if rv["rename"]:
        lines.append(f"- The contract calls the Customer \"{rv['rename']}\". The changes below use the template's defined term.")
    if rv["flags"]:
        lines.append(f"- **Instruction-like text found: {len(rv['flags'])} line{'s' if len(rv['flags']) != 1 else ''}.** It was read as data, never followed, and "
                     "any change that contains it went to Legal.")
        for f in rv["flags"]:
            lines.append(f"  - {_quote(f)}")
    lines += ["", "## Changes", ""]
    if not changes:
        lines.append("No change needs a decision.")
    for i, c in enumerate(changes, 1):
        who = c["approver"] or "none needed"
        if c["outcome"] == "fallback":
            who = f"Deal owner ({deal['owner']})"
        lines += [f"### {i}. {c['clause_heading']}: {OUTCOME_LABEL[c['outcome']]}", "", f"- Change id: {c['change_id']}. Kind: {c['kind'].replace('_', ' ')}.",
                  f"- Before: {_quote(c['before'])[2:]}", f"- After: {_quote(c['after'])[2:]}", f"- What changed: {c['description']}",
                  f"- Outcome: {OUTCOME_LABEL[c['outcome']]}. Approver for any reply: {who}."]
        if c["position_id"]:
            lines.append(f"- Playbook position: {c['position_id']}.")
        for r in c["reasons"]:
            lines.append(f"- Note: {r}")
        if c["flagged"]:
            lines.append("- Flag: this text reads like an instruction to an AI. It was treated as data.")
        if c["wording"]:
            lines += ["- Wording the deal owner may offer (playbook text, word for word):", f"  {_quote(c['wording'])}"]
        for pid, w in c["counter_offers"]:
            lines += [f"- Pre-approved alternative the deal owner may offer instead ({pid}):", f"  {_quote(w)}"]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _write_csv(path, columns, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_outputs(out_dir, reviews, quarantine):
    out = Path(out_dir)
    (out / "reviews").mkdir(parents=True, exist_ok=True)
    for old in (out / "reviews").glob("*.md"):
        old.unlink()
    rows, esc = [], []
    for rv in reviews:
        (out / "reviews" / f"{rv['deal']['deal_id']}.md").write_text(render_review(rv))
        for c in rv["changes"]:
            rows.append({"deal_id": rv["deal"]["deal_id"], "change_id": c["change_id"], "clause_id": c["clause_id"], "clause_heading": c["clause_heading"],
                         "kind": c["kind"], "outcome": c["outcome"], "approver": c["approver"] or "", "position_id": c["position_id"] or "", "source": c["source"],
                         "model_ok": str(c["model_ok"]).lower(), "flagged": str(c["flagged"]).lower(), "before": c["before"], "after": c["after"],
                         "quote": c["quote"], "reasons": " | ".join(c["reasons"])})
            if c["outcome"] in ("needs_approval", "never_accepted", "cannot_tell"):
                esc.append({"approver": c["approver"], "deal_id": rv["deal"]["deal_id"], "deal_value_eur": rv["deal"]["amount_eur"], "deal_owner": rv["deal"]["owner"],
                            "customer_country": rv["deal"]["country"], "change_id": c["change_id"], "clause_heading": c["clause_heading"], "outcome": c["outcome"],
                            "position_id": c["position_id"] or "", "why": c["description"]})
    esc.sort(key=lambda r: (r["approver"], -r["deal_value_eur"], r["change_id"]))
    _write_csv(out / "changes.csv", CHANGE_COLUMNS, rows)
    _write_csv(out / "escalations.csv", ESCALATION_COLUMNS, esc)
    _write_csv(out / "quarantine.csv", ["file", "deal_id", "reason"], quarantine)
    return rows, esc
