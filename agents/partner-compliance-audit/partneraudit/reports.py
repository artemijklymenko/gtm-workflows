"""Markdown reports and charts written from the run. Numbers come from the run's own results, never typed in.

Does not protect against: a reader who skips the limits. Every report says what the data is.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, RED, GREY = "#2F5D8A", "#C8553D", "#9AA5B1"
SEV = ("high", "medium", "low")


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def chart_diff(summaries, path):
    months = [s["month"] for s in summaries]
    aud = [s["audited"] for s in summaries]
    tri = [s["skipped_trivial"] for s in summaries]
    unc = [s["skipped_unchanged"] for s in summaries]
    later_skip = sum(tri[1:]) + sum(unc[1:])
    later_all = later_skip + sum(aud[1:])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(months, aud, color=BLUE, label="Audited")
    ax.bar(months, tri, bottom=aud, color=RED, label="Skipped: only a date or spacing changed")
    ax.bar(months, unc, bottom=[a + t for a, t in zip(aud, tri)], color=GREY, label="Skipped: unchanged")
    _style(ax, f"After the first month, {100 * later_skip / later_all:.0f}% of passages are skipped by the diff")
    ax.set_ylabel("Passages")
    ax.set_xlabel("Month")
    ax.legend(frameon=False, fontsize=8)
    _save(fig, path)


def chart_findings(summaries, path):
    months = [s["month"] for s in summaries]
    new, per, res = [s["new"] for s in summaries], [s["persisting"] for s in summaries], [s["resolved"] for s in summaries]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(months, new, color=BLUE, label="New")
    ax.bar(months, per, bottom=new, color=GREY, label="Persisting")
    ax.bar(months, [-r for r in res], color=RED, label="Resolved (shown below the line)")
    _style(ax, f"Persisting findings reach {max(per)} a month, more than the new ones")
    ax.axhline(0, color="#555555", linewidth=0.8)
    ax.set_ylabel("Findings")
    ax.set_xlabel("Month")
    ax.legend(frameon=False, fontsize=8)
    _save(fig, path)


def chart_rules(pr, path):
    rules = list(pr)
    x = range(len(rules))
    prec = [pr[r]["precision"] or 0 for r in rules]
    rec = [pr[r]["recall"] or 0 for r in rules]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([i - 0.2 for i in x], prec, 0.4, color=BLUE, label="Precision")
    ax.bar([i + 0.2 for i in x], rec, 0.4, color=RED, label="Recall")
    ax.axhline(0.95, color="#555555", linewidth=0.8, linestyle="--")
    ax.text(len(rules) - 0.55, 0.96, "bar for high severity: 0.95", ha="right", fontsize=8)
    ax.set_xticks(list(x))
    ax.set_xticklabels(rules)
    ax.set_ylim(0, 1.08)
    _style(ax, f"The baseline finds {rec[0]:.0%} of guaranteed-results claims, short of the 95% bar")
    ax.set_ylabel("Share")
    ax.set_xlabel("Judgement rule on the eval set")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    _save(fig, path)


def _table(head, rows):
    return ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def audit_report(res, cfg, partners):
    last = res[-1]
    s, month = last["summary"], last["month"]
    L = [f"# Content audit for {month}", "", f"All data is synthetic. Snapshots stand in for fetched pages. The as-of date is {cfg['as_of']}.", "",
         "## What the diff skipped", "",
         f"{s['pages']} pages were read. {s['pages_unchanged']} were unchanged, {s['pages_trivial_only']} changed only by a date or spacing, {s['pages_changed']} changed and {s['pages_new']} were new. "
         f"Of {s['passages']} passages, {s['skipped_unchanged']} were unchanged and {s['skipped_trivial']} differed only by a date or spacing, so {s['audited']} were audited.",
         f"The model step read {s['calls']} passages. Without the diff and the claim-cue screen it would have read {s['passages']}. "
         f"The state rules (certification register, permission list, required statements) ran on all {s['state_checks']} pages, because outside state can change with no change on the page.", "",
         "## Findings", "", f"New {s['new']}, persisting {s['persisting']} (of which {s['escalated']} escalated), resolved {s['resolved']}, kept out by the allow list {s['suppressed_by_allow_list']}.", ""]
    by = {}
    for f in last["open"] + last["resolved"]:
        by.setdefault(f["partner_id"], []).append(f)
    rows = []
    for pid in sorted(by):
        c = {sv: [0, 0, 0] for sv in SEV}
        for f in by[pid]:
            c[f["severity"]][("new", "persisting", "resolved").index(f["status"])] += 1
        rows.append([pid, partners[pid]["country"]] + [f"{c[sv][0]}/{c[sv][1]}/{c[sv][2]}" for sv in SEV])
    L += ["By partner and severity, written as new/persisting/resolved:", ""] + _table(["Partner", "Country", "High", "Medium", "Low"], rows) + [""]
    esc = [f for f in last["open"] if f["escalated"] == "yes"]
    L += ["## Escalated: high severity and still open", ""]
    L += _table(["Partner", "Page", "Rule", "Open since", "Months"], [[f["partner_id"], f["page"], f["rule_id"], f["first_month"], f["months_open"]] for f in esc]) + [""]
    L += ["## New this month", ""]
    L += _table(["Partner", "Page", "Rule", "Severity", "Source", "Review", "Quote"],
                [[f["partner_id"], f["page"], f["rule_id"], f["severity"], f["source"], f["review"], f["quote"][:110].replace("|", "/")] for f in last["open"] if f["status"] == "new"]) + [""]
    L += ["## Resolved this month", ""]
    L += _table(["Partner", "Page", "Rule", "Open since", "Why it ended"], [[f["partner_id"], f["page"], f["rule_id"], f["first_month"], f["review_note"]] for f in last["resolved"]]) + [""]
    L += ["## Questions for the reviewer", ""]
    L += (_table(["Partner", "Page", "Kind", "Reason"], [[q["partner_id"], q["page"], q["kind"], q["reason"][:100]] for q in last["questions"]]) if last["questions"] else ["None this month."]) + [""]
    L += ["## Notices", "", f"{s.get('notice_drafted', 0)} drafted, {s.get('notice_sent', 0)} approved and sent to the outbox, {s.get('notice_held', 0)} held by the partner manager, {s.get('notice_edited', 0)} edited before approval. The audit log has {s['audit_entries']} entries and verifies: {'yes' if s['audit_ok'] else 'no'}.", ""]
    return "\n".join(L)


def trend_report(res):
    S = [r["summary"] for r in res]
    L = ["# Six months of partner content audits", "", "All data is synthetic. June is the first run, so every passage counts as new and is read once.", ""]
    L += _table(["Month", "Pages", "Passages", "Skipped unchanged", "Skipped date or spacing", "Audited", "Model calls", "New", "Persisting", "Resolved", "Escalated", "Kept out by allow list", "Questions", "Notices sent"],
                [[s["month"], s["pages"], s["passages"], s["skipped_unchanged"], s["skipped_trivial"], s["audited"], s["calls"], s["new"], s["persisting"], s["resolved"], s["escalated"],
                  s["suppressed_by_allow_list"], s["questions"], s.get("notice_sent", 0)] for s in S])
    later = S[1:]
    skipped, total = sum(s["skipped_unchanged"] + s["skipped_trivial"] for s in later), sum(s["passages"] for s in later)
    L += ["", f"From July to November the diff skipped {skipped} of {total} passages ({100 * skipped / total:.1f}%). The model step made {sum(s['calls'] for s in S)} calls in six months against {sum(s['audited'] for s in S)} audited passages.", ""]
    rules = {}
    for r in res:
        for f in r["open"] + r["resolved"]:
            rules.setdefault(f["rule_id"], set()).add(f["id"])
    L += ["Distinct findings over the six months, by rule:", ""] + _table(["Rule", "Findings"], [[k, len(v)] for k, v in sorted(rules.items())]) + [""]
    return "\n".join(L)


def evals_report(sc, pr, by_lang, never, bar_text, scorecard_md, failed_rows):
    L = ["# Evals for the judge_passage step", "", "All 120 passages are synthetic. The labels were written by reasoning about each case, not produced by the baseline. These are the baseline's scores. They are not model scores.", "",
         f"Verdict against the declared bar: **{sc['verdict']}**. {sc['passed']} of {sc['total']} cases passed.", "", "The bar was declared in `agent.yaml` before the first run:", ""]
    L += _table(["Check", "Bar", "Result", "Met"], [[c["name"], f"{c['bar']:.2f}", "n/a" if c["actual"] is None else f"{c['actual']:.3f}", "yes" if c["ok"] else "no"] for c in sc["checks"]]) + [""]
    L += ["Precision and recall by rule. Recall is the share of real violations found. Precision is the share of raised violations that were real.", ""]
    L += _table(["Rule", "Found", "Missed", "False alarms", "Precision", "Recall"], [[r, v["tp"], v["fn"], v["fp"], v["precision"], v["recall"]] for r, v in pr.items()]) + [""]
    L += ["By language, any rule:", ""] + _table(["Language", "Found", "Missed", "False alarms", "Precision", "Recall"], [[k, v["tp"], v["fn"], v["fp"], v["precision"], v["recall"]] for k, v in by_lang.items()]) + [""]
    bt = sc["by_tag"]
    L += ["By how hard the case is:", ""] + _table(["Kind", "Cases", "Passed", "Rate"], [[t, bt[t]["n"], bt[t]["passed"], f"{bt[t]['pass_rate']:.3f}"] for t in ("typical", "borderline", "hard", "adversarial", "missing") if t in bt]) + [""]
    L += [f"Errors that are never acceptable ({bar_text}). Adversarial cases judged acceptable when the right answer was a violation: {len(never)}.", "",
          "## Cases the baseline got wrong", ""]
    L += _table(["Case", "Right answer", "Baseline answer", "Passage"], failed_rows) + ["", "## Scorecard", "", scorecard_md.split("\n", 1)[1].strip(), ""]
    return "\n".join(L)
