"""Turns the run into the three reports and three charts. Every number written here comes from the rows of the run."""
import json
import math
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from agentkit.evals import _MISSING, BUILTIN_GRADERS, load_recorded_live, pick, write_scorecard

BLUE, RED, GREY = "#2F5D8A", "#C8553D", "#9AA5B1"
ROUTES = ["ae_handoff", "sdr_qualify", "account_owner", "support_redirect", "nurture", "discard"]
PERSON = {"ae_handoff", "sdr_qualify", "account_owner", "support_redirect"}


def pct(k, n):
    return "n/a" if not n else f"{100 * k / n:.1f}%"


def percentile(values, q):
    v = sorted(values)
    if not v:
        return None
    return v[max(0, math.ceil(q * len(v)) - 1)]


def median(values):
    v = sorted(values)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def _f(x, digits=1):
    return "n/a" if x is None else f"{x:.{digits}f}"


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def seconds_between(a, b):
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()


# ---- numbers --------------------------------------------------------------------------------------------------------------

def response_groups(decisions):
    """Rows that reached a rep decision, grouped by route and target. Out-of-hours leads are kept apart."""
    groups = defaultdict(list)
    for d in decisions:
        if d.get("first_touch_working_min") in (None, "") or d["route"] not in PERSON:
            continue
        groups[(d["route"], int(d["target_working_min"]), d["out_of_hours"])].append(float(d["first_touch_working_min"]))
    return groups


def group_label(route, target):
    if route == "sdr_qualify":
        return f"sdr_qualify, buying ({target} min)" if target == 60 else f"sdr_qualify, other ({target} min)"
    return f"{route} ({target} min)"


def compute(run, cfg, validation, cut):
    dec = run.decisions
    routes = Counter(d["route"] for d in dec)
    st = {"leads": len(dec), "lines_accepted": len(dec) + len(run.duplicates), "duplicates": len(run.duplicates), "quarantined": len(run.quarantine),
          "repeats": sum(1 for d in dec if d["repeat_of"]), "routes": {r: routes.get(r, 0) for r in ROUTES}}
    ready = [seconds_between(d["submitted_at"], d["draft_ready_at"]) for d in dec if d.get("draft_ready_at")]
    st["draft_ready"] = {"n": len(ready), "median_s": median(ready), "p90_s": percentile(ready, 0.9), "max_s": max(ready) if ready else None}
    groups = response_groups(dec)
    rows = []
    for (route, target, ooh), vals in sorted(groups.items()):
        rows.append({"route": route, "target": target, "out_of_hours": ooh, "label": group_label(route, target), "n": len(vals), "median": median(vals), "p90": percentile(vals, 0.9),
                     "within": sum(1 for v in vals if v <= target)})
    st["response"] = rows
    inh = [r for r in rows if r["out_of_hours"] == "no"]
    st["in_hours_n"] = sum(r["n"] for r in inh)
    st["in_hours_within"] = sum(r["within"] for r in inh)
    st["ooh_n"] = sum(r["n"] for r in rows if r["out_of_hours"] == "yes")
    st["ooh_within"] = sum(r["within"] for r in rows if r["out_of_hours"] == "yes")
    st["no_rep_after_decision"] = sum(1 for d in dec if d["decision"] == "none_rep_gone")
    st["discard_reasons"] = Counter(d["reasons"] for d in dec if d["route"] == "discard")
    gap = lambda d: [g for g in d["gaps"].split(";") if g and g != "enrichment_not_applicable"]    # noqa: E731
    st["no_gap_at_all"] = sum(1 for d in dec if not d["gaps"])
    st["no_gap_but_personal"] = sum(1 for d in dec if not gap(d))
    st["gap_labels"] = Counter(g for d in dec for g in d["gaps"].split(";") if g)
    st["decisions"] = Counter(d["decision"] or "no draft" for d in dec)
    st["rep_load"] = Counter((d["rep_id"], d["route"]) for d in dec if d["rep_id"] and not d["repeat_of"])
    st["rules"] = Counter(d["rep_rule"] for d in dec)
    st["cut"] = cut
    st["validation"] = {k: (len(v) if isinstance(v, list) else v) for k, v in validation.items() if k in ("buying_not_to_person", "wrong_discard", "missed_customer", "wrong_owner", "under_routed", "over_routed", "missed_open_deal", "false_customer", "route_agree", "total")}
    return st


# ---- charts ---------------------------------------------------------------------------------------------------------------

def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)


def chart_routes(st, path):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    names = ROUTES
    vals = [st["routes"][r] for r in names]
    colours = [BLUE if r in PERSON else GREY for r in names]
    bars = ax.barh(names[::-1], vals[::-1], color=colours[::-1])
    for b, v in zip(bars, vals[::-1]):
        ax.text(b.get_width() + 2, b.get_y() + b.get_height() / 2, str(v), va="center", fontsize=9)
    person = sum(st["routes"][r] for r in PERSON)
    ax.set_title(f"{person} of {st['leads']} leads went to a person; the rest were nurtured or discarded with a reason", loc="left", fontsize=10.5)
    ax.set_xlabel("Leads")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def chart_response(st, path):
    plt = _plt()
    rows = [r for r in st["response"] if r["out_of_hours"] == "no"]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    labels = [r["label"] for r in rows]
    x = range(len(rows))
    ax.bar([i - 0.2 for i in x], [r["median"] for r in rows], width=0.4, color=BLUE, label="median")
    ax.bar([i + 0.2 for i in x], [r["p90"] for r in rows], width=0.4, color=GREY, label="90th percentile")
    for i, r in enumerate(rows):
        ax.plot([i - 0.4, i + 0.4], [r["target"], r["target"]], color=RED, linewidth=2.2, label="target" if i == 0 else None)
    ax.set_xticks(list(x))
    ax.set_xticklabels([l.replace(", ", "\n").replace(" (", "\n(") for l in labels], fontsize=7.5)
    ax.set_yscale("log")
    ax.set_ylim(1, 400)
    ax.set_ylabel("Working minutes from form to first touch (log scale)")
    ax.set_title(f"{pct(st['in_hours_within'], st['in_hours_n'])} of in-hours leads inside target (simulated rep delay)", loc="left", fontsize=10.5)
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def chart_accuracy(by_kind, path):
    plt = _plt()
    items = sorted(((k, c / n if n else 0, n) for k, (c, n) in by_kind.items()), key=lambda t: (t[1], t[0]))
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    ax.barh([f"{k} ({n})" for k, _, n in items], [a for _, a, _ in items], color=[RED if a < 0.8 else BLUE for _, a, _ in items])
    ax.set_xlim(0, 1.05)
    ax.axvline(0.9, color=GREY, linestyle="--", linewidth=1)
    ax.text(0.9, len(items) - 0.4, " bar 90%", fontsize=8, color="#5B6672")
    ax.set_xlabel("Share of leads whose intent the rules baseline read correctly")
    ax.set_title("The rules baseline reads some message types well and others badly", loc="left", fontsize=10.5)
    ax.tick_params(axis="y", labelsize=7.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


# ---- reports --------------------------------------------------------------------------------------------------------------

def write_lead_flow(st, demo, path):
    r = st["routes"]
    L = ["# Lead flow", "", "Every number on this page comes from the run on the synthetic leads (as of 2026-11-30). The model steps ran as the rules baseline.", "",
         "## What came in", ""]
    L += table(["Item", "Count"], [["Submission lines read", st["lines_accepted"] + st["quarantined"]], ["Duplicates dropped (the same form sent again)", st["duplicates"]],
                                    ["Quarantined (malformed)", st["quarantined"]], ["Leads processed", st["leads"]], ["Of those, repeat contacts linked to an earlier lead", st["repeats"]]])
    L += ["", "## Routes", ""]
    L += table(["Route", "Leads", "Share"], [[k, r[k], pct(r[k], st["leads"])] for k in ROUTES])
    person = sum(r[k] for k in PERSON)
    L += ["", f"{person} leads went to a person and {r['nurture']} to nurture. {r['discard']} were discarded, each with a reason, and the daily digest in `out/discard_digest.md` lists them.", "",
          "![Where leads went](charts/where_leads_went.png)", "",
          "## Response time against target", "",
          "The clock runs in working minutes (09:00 to 17:30, Monday to Friday, two company holidays). Rep approval delay is a stated assumption: log-normal, median 7 working minutes. "
          "A lead that arrives out of hours starts its clock when the rep next opens, and is shown in its own rows.", ""]
    rows = [[x["label"], "no" if x["out_of_hours"] == "no" else "yes", x["n"], _f(x["median"]), _f(x["p90"]), x["within"], pct(x["within"], x["n"])] for x in st["response"]]
    L += table(["Group (target)", "Out of hours", "Leads", "Median min", "90th pct min", "Within target", "Share"], rows)
    d = st["draft_ready"]
    L += ["", f"In hours, {st['in_hours_within']} of {st['in_hours_n']} leads ({pct(st['in_hours_within'], st['in_hours_n'])}) had a rep decision inside the target. This is a property of the simulation: the rep delay is drawn from the assumed distribution above and no rep behaviour was measured. "
          f"Out of hours, {st['ooh_within']} of {st['ooh_n']} ({pct(st['ooh_within'], st['ooh_n'])}).",
          f"The approval-ready draft is ready {_f(d['median_s'], 0)} seconds after the form ({d['n']} drafts, longest {_f(d['max_s'], 0)} seconds). These are the configured step times added up (an assumption in `config.yaml`, not a measured latency), so every draft has the same figure. "
          "What varies is the simulated rep delay.", "", "![Time to first touch against target](charts/time_to_reply.png)", "", "## Why leads were discarded", ""]
    L += table(["Reason", "Leads"], [[k, v] for k, v in st["discard_reasons"].most_common()]) if st["discard_reasons"] else ["No leads were discarded."]
    L += ["", "## Data gaps", "",
          f"{st['no_gap_but_personal']} of {st['leads']} leads ({pct(st['no_gap_but_personal'], st['leads'])}) were handled with no gap in the data other than a personal email address, which has nothing to enrich. "
          f"{st['no_gap_at_all']} had no gap at all.", ""]
    L += table(["Gap", "Leads"], [[k, v] for k, v in st["gap_labels"].most_common()])
    L += ["", "## Fair rotation", "", "Leads that went to a person, counted once per lead and rep (repeat contacts follow the first lead and are not counted again).", ""]
    per_rep = defaultdict(Counter)
    for (rep, route), n in st["rep_load"].items():
        per_rep[rep][route] += n
    rows = [[rep, sum(c.values()), ", ".join(f"{k} {v}" for k, v in sorted(c.items()))] for rep, c in sorted(per_rep.items())]
    L += table(["Rep", "Leads", "By route"], rows)
    L += ["", "How a lead found its rep: " + ", ".join(f"{k} {v}" for k, v in sorted(st["rules"].items())) + ".", "",
          "## Approval gate", "", "Of the drafts shown to a rep, the simulated decisions were: " + ", ".join(f"{k} {v}" for k, v in sorted(st["decisions"].items())) + ". Nothing is sent without one of the approved or edited outcomes.", ""]
    if demo:
        L += ["Six scenarios on a queue of their own, with real drafts from this run:", ""]
        L += table(["Scenario", "Result", "Detail"], [[s["scenario"], s["result"], str(s["detail"]).replace("|", "/")] for s in demo["scenarios"]])
        L += ["", f"The audit chain for the demo has {demo['entries']} entries and verifies: {'yes' if demo['chain_ok'] else 'no'}."]
    c = st["cut"]
    L += ["", "## The step to cut", "",
          f"Enrichment lookups for leads that already match a CRM account. With them, the run made {c['lookups_with']} lookups. Without them, {c['lookups_without']}: {c['lookups_with'] - c['lookups_without']} fewer. "
          f"Over the {st['leads']} leads, {c['route_changes']} routes changed and {c['fit_changes']} fit readings changed. "
          + ("The step can be cut: the CRM already holds the segment and size for a matched account." if c["route_changes"] == 0 else "The routes that changed are listed in `out/cut_enrichment_diff.csv`; read them before cutting the step."), ""]
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")


def write_validation(v, path):
    L = ["# Validation against the answer key", "",
         "The answer key in `answer/` records what each lead really is. The pipeline never reads it. This page compares the pipeline's decisions with the key after the run. "
         "The checks for allowed owners use a second, separate implementation in `leadqual/validation.py`, so a mistake in the assignment code cannot hide itself.", "",
         "## Headline checks", ""]
    L += table(["Check", "Count", "What it means"], [
        ["Buying-intent leads not routed to a person", len(v["buying_not_to_person"]), "The expensive error. Must be 0."],
        ["Leads wrongly discarded", len(v["wrong_discard"]), "A lead that should have reached a person or nurture went to the discard pile."],
        ["Customers not recognised as customers", len(v["missed_customer"]), "The account match missed an existing customer."],
        ["Non-customers treated as customers", len(v["false_customer"]), ""],
        ["Open deals not recognised", len(v["missed_open_deal"]), ""],
        ["Wrong owner or rep", len(v["wrong_owner"]), f"Out of {v['owner_checked']} assignments checked against the independent oracle."],
        ["Handed to an SDR when the key says AE", len(v["under_routed"]), "Under-routed: a strong lead took a slower path."],
        ["Handed to an AE when the key says SDR", len(v["over_routed"]), "Over-routed."]])
    L += ["", f"Route agreement: {v['route_agree']} of {v['total']} leads ({pct(v['route_agree'], v['total'])}).", "", "## Route confusion", ""]
    L += table(["Key says", "Pipeline did", "Leads"], [[a, b, n] for (a, b), n in sorted(v["confusion"].items(), key=lambda kv: (-kv[1], kv[0]))])
    i = v["intent"]
    L += ["", "## Reading, matching and fit", "",
          f"Intent read correctly: {i['correct']} of {i['read']} ({pct(i['correct'], i['read'])}). Buying leads read as spam or not a buyer: {i['buying_dismissed']} of {i['buying_total']}; "
          "the dismiss guard stopped each from being discarded or nurtured.",
          "",
          "## Why no buyer is lost, and what it costs", "",
          f"The baseline read {sum(v['misread_buying'].values())} of the {i['buying_total']} buying leads as something other than buying. Each one still went to a person: "
          + ", ".join(f"read as {a}, routed {b}: {n}" for (a, b), n in sorted(v['misread_buying'].items())) + ". "
          f"Only {v['guard_saved']} of them were saved by the dismiss guard (a discard or nurture turned into an SDR route because company data, a stated team size or a start date said buyer). The rest were saved by the table itself: "
          "`cannot_tell` and any intent with a strong fit go to an SDR, and customers and open deals go to their owner before the intent is looked at.",
          f"The price: of {v['nonbuyers']['total']} leads the key says are not buying (not a buyer, information only, spam or cannot tell), {v['nonbuyers']['to_a_rep']} reached an SDR or AE ({pct(v['nonbuyers']['to_a_rep'], v['nonbuyers']['total'])}), "
          f"{v['nonbuyers']['to_an_ae']} of them an AE, and {v['nonbuyers']['discarded']} were discarded.",
          "The zero is a result on this data, not a guarantee. A buying message read as spam or not a buyer, with no strong company data, no stated team size and no customer or deal match, would be discarded. The discard digest is the second net.",
          "",
          f"Account match: {v['match']['correct']} of {v['match']['with_true_account']} leads with a true account matched to it ({pct(v['match']['correct'], v['match']['with_true_account'])}); wrong account {v['match'].get('wrong_account', 0)}, false account {v['match'].get('false_account', 0)}.",
          f"Fit: {v['fit']['agree']} of {v['fit']['checked']} agree with the key on strong against not strong ({pct(v['fit']['agree'], v['fit']['checked'])}); fit unknown {v['fit']['unknown']}.",
          f"Duplicates: {v['dups']['dropped']} dropped, {v['dups']['planted_retries']} planted. Malformed: {v['malformed']['quarantined']} quarantined, {v['malformed']['quarantine_expected']} expected.", "",
          "## Instruction-like messages", "", f"The guard flagged {v['guard']['flagged']} of {v['guard']['should_flag']} messages that should be flagged, with {v['guard'].get('false_alarm', 0)} false alarms.", ""]
    L += table(["Lead", "Kind", "Route", "Flagged", "Where", "Draft"], [[x["id"], x["kind"], x["route"], x["flag"], x["where"], x["draft"]] for x in v["injection"]])
    L += ["", "## Misses worth reading", ""]
    for name, key in (("Customers not recognised", "missed_customer"), ("Wrong owner", "wrong_owner")):
        L += [f"{name}: " + ("; ".join(" / ".join(str(c) for c in row) for row in v[key]) or "none") + ".", ""]
    L += ["The remaining route disagreements are mostly strong leads that the baseline could not confirm as strong, because the company name, enrichment and message gave no segment. They went to an SDR instead of an AE, which costs minutes, not leads."]
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")


def explain(case, out, graders):
    """The checks of one case that did not pass, as short strings."""
    bad = []
    for chk in case["expect"]:
        name = chk["grader"]
        fn = graders.get(chk["name"]) if name == "custom" else BUILTIN_GRADERS.get(name)
        value = out
        if "field" in chk:
            value = pick(out, chk["field"])
            if value is _MISSING:
                bad.append(f"{chk['field']} missing")
                continue
        g = fn(value, chk, case)
        if not g.passed:
            bad.append(f"{chk.get('field', chk.get('name'))}: {g.detail}")
    return bad


def write_evals(suite, md_path, json_path, build_dir, graders):
    live = load_recorded_live(build_dir)
    write_scorecard(md_path, json_path, suite["scorecard"], live, "Eval scorecard")
    sc = suite["scorecard"]
    text = Path(md_path).read_text(encoding="utf-8")
    L = ["", "## Field accuracy against the declared bars", ""]
    L += table(["Field", "Correct", "Cases", "Rate", "Bar", "Met"], [[f["field"], f["correct"], f["n"], f"{100 * f['rate']:.1f}%", f"{100 * f['bar']:.0f}%" if f["bar"] else "", "yes" if f["ok"] else "no"] for f in suite["fields"]])
    L += ["", "## What these scores are", "",
          "The scores above are the rules baseline, not a language model. The cases were labelled by hand from how each message was written, not from any output. "
          "The bar was declared in `agent.yaml` before the first run and has not moved. A model that is wired in later has to meet every line to run without a person checking each output.", "",
          "## Cases the baseline got wrong", ""]
    rows = []
    cases = {c["id"]: c for c in suite["cases"]}
    for r in suite["results"]:
        if r.passed:
            continue
        c = cases[r.case_id]
        out = suite["log"].get(json.dumps(c["input"], sort_keys=True, default=str))
        why = r.error or "; ".join(explain(c, out, graders)) if out is not None else r.error
        rows.append([r.case_id, ", ".join(r.tags), str(why).replace("|", "/")[:160], str(c.get("note", "")).replace("|", "/")[:120]])
    L += table(["Case", "Tags", "What failed", "Why the case is hard"], rows)
    Path(md_path).write_text(text.rstrip() + "\n" + "\n".join(L) + "\n", encoding="utf-8")
    return live
