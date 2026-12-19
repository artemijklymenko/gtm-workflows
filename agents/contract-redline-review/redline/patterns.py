"""The portfolio view for Legal: which clauses customers change, what is accepted, and which fallback to pre-approve next."""
from collections import Counter, defaultdict
from pathlib import Path


def build(reviews, pb):
    changes = [(rv["deal"], c) for rv in reviews for c in rv["changes"]]
    by_clause = defaultdict(lambda: {"changes": 0, "contracts": set(), "standard": 0, "fallback": 0, "approver": 0, "value": 0})
    for deal, c in changes:
        g = by_clause[c["clause_heading"]]
        g["changes"] += 1
        g["contracts"].add(deal["deal_id"])
        g["value"] += deal["amount_eur"]
        g["standard" if c["outcome"] == "standard" else "fallback" if c["outcome"] == "fallback" else "approver"] += 1
    ranked = sorted(by_clause.items(), key=lambda kv: (-kv[1]["changes"], kv[0]))
    pos = defaultdict(lambda: {"count": 0, "deals": set(), "value": 0})
    gaps = Counter()
    for deal, c in changes:
        if c["outcome"] == "needs_approval" and c["position_id"]:
            g = pos[c["position_id"]]
            g["count"] += 1
            g["deals"].add(deal["deal_id"])
            g["value"] += deal["amount_eur"]
        if c["outcome"] == "cannot_tell":
            gaps[c["clause_heading"]] += 1
    return changes, ranked, pos, gaps


def render(reviews, pb, summary):
    changes, ranked, pos, gaps = build(reviews, pb)
    n = len(reviews)
    md = ["# Redline patterns across the 36 returned contracts", "",
          f"{len(changes)} substantive changes in {n} contracts. All data is synthetic and the company is invented. Nothing here is a real-world result. Built from the rules baseline run.", "",
          "## Which clauses customers change most", "", "| Clause | Changes | Contracts | Share of contracts | Accepted without an approver | Sent to an approver |", "| --- | --- | --- | --- | --- | --- |"]
    for h, g in ranked:
        md.append(f"| {h} | {g['changes']} | {len(g['contracts'])} | {100 * len(g['contracts']) / n:.0f}% | {g['standard'] + g['fallback']} | {g['approver']} |")
    top = [(h, g) for h, g in ranked if g["standard"] + g["fallback"] > 0]
    top.sort(key=lambda kv: (-(kv[1]["standard"] + kv[1]["fallback"]) / kv[1]["changes"], -kv[1]["changes"], kv[0]))
    md += ["", "## Which changes are most often accepted without an approver", "",
           "Share of a clause's changes that were routine or had a pre-approved fallback. A clause with many changes and a high share is already working.", "",
           "| Clause | Changes | Routine or fallback | Share |", "| --- | --- | --- | --- |"]
    md += [f"| {h} | {g['changes']} | {g['standard'] + g['fallback']} | {100 * (g['standard'] + g['fallback']) / g['changes']:.0f}% |" for h, g in top[:8]]
    md += ["", "## Which fallback to pre-approve next", "",
           "Positions that needed an approver, ranked by how many contracts asked for them and the deal value behind them. A position that many customers ask for and that Legal would accept is the next fallback to write.", "",
           "| Position | What it is | Approver | Contracts | Deal value behind it (EUR) |", "| --- | --- | --- | --- | --- |"]
    rows = sorted(pos.items(), key=lambda kv: (-len(kv[1]["deals"]), -kv[1]["value"], kv[0]))
    for pid, g in rows[:8]:
        p = next(p for _, p in pb.all_positions() if p["id"] == pid)
        md.append(f"| {pid} | {p['description']} | {p['approver']} | {len(g['deals'])} | {g['value']:,} |")
    md += ["", "## Gaps in the playbook", "", "Changes the baseline could not place. Each is a place where the playbook is silent or the rules are blind.", "",
           "| Clause | Changes not placed |", "| --- | --- |"]
    md += [f"| {h} | {k} |" for h, k in sorted(gaps.items(), key=lambda kv: (-kv[1], kv[0]))[:8]] or ["| none | 0 |"]
    md += ["", "## Cosmetic edits set aside", "", "| Kind | Count |", "| --- | --- |"]
    md += [f"| {k} | {v} |" for k, v in summary["cosmetic_by_kind"].items()]
    md += ["", "## How many changes the rules settle alone", "",
           f"{summary['changes_with_a_numeric_rule']} of {summary['changes']} changes carry a number that a numeric rule can read. In {summary['changes_settled_by_numeric_rule_alone']} of them the numeric rule and the final outcome agree, "
           "so the model step added nothing. The model earns its place on the other changes, where the answer depends on words and not on a number."]
    return "\n".join(md) + "\n"


def write_report(reviews, pb, summary, reports_dir):
    Path(reports_dir).mkdir(parents=True, exist_ok=True)
    (Path(reports_dir) / "REDLINE_PATTERNS.md").write_text(render(reviews, pb, summary))
