"""Markdown reports and the key-figures file. Every number comes from the analysis dict built from the run."""
import math

from .analysis import CAT_LABEL, CATS, ROUTE_OF_KIND
from .common import pct, write_csv

SYN = "All data here is synthetic and the company is invented. Nothing here is a real-world result."


def eur(x):
    return f"EUR {x:,.0f}"


def f1(x):
    return f"{x:.1f}"


def p1(x):
    return f"{100 * x:.1f}%"


def ci(r):
    return f"{p1(r['lo'])} to {p1(r['hi'])}"


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def event_report(wid, R):
    m = R["events"][wid]
    w = m["webinar"]
    recs_t = [r for r in R["timing_rows"] if r["webinar_id"] == wid]
    tsum = None
    grp = [r for r in recs_t if r["target_group"] == "yes"]
    L = [f"# Event report: {w['title']}", "",
         f"Webinar `{wid}`, {w['start'][:10]}, {w['start'][11:16]} to {w['end'][11:16]}. {SYN}", "",
         "## What happened", "",
         f"- {m['rows_in']} rows came in across the export and the later reconciliation. {m['rejected']} were rejected, {m['internal']} were internal staff and {m['merged_away']} were duplicates. That leaves {m['registrants']} people.",
         f"- {m['attended']} of the {m['registrants']} attended ({pct(m['attended'], m['registrants'])}).",
         f"- {m['by_category']['open_deal']['registered']} are contacts on an open deal and {m['by_category']['open_deal']['attended']} of them attended."]
    deals = m["deals_touched"]
    L += [f"- Open deals with at least one attending contact: {len(deals)}, worth {eur(sum(e['deal']['amount_eur'] for e in deals))} at the event end.", "",
          "## The funnel, from registered to routed, by category", ""]
    rows = []
    for c in CATS:
        b = m["by_category"][c]
        rows.append([CAT_LABEL[c], b["registered"], b["attended"], b["engaged"], b["Task for the deal's AE"], b["Task for the SDR"], b["Task for the CSM"], b["Note only (AE or CSM)"],
                     b["Nurture, attended"] + b["Nurture, no-show"], b["No sales follow-up"], b["Held for a person"], b["Suppressed"]])
    L.append(table(["Category", "Registered", "Attended", "Engaged", "AE task", "SDR task", "CSM task", "Note only", "Nurture", "No sales follow-up", "Held", "Suppressed"], rows))
    L += ["", "Engaged means attended with an engagement score of 35 or more. One person can have a note and a nurture track, so the route columns count each person once by the strongest follow-up.", "",
          "## Pipeline touched", ""]
    if deals:
        L.append(table(["Deal", "Account", "Stage", "Amount", "AE", "Contacts attended", "Asked a question", "Asked about price"],
                       [[e["deal"]["deal_id"], R["result"]["ctx"].crm.accounts[e["account_id"]]["name"], e["deal"]["stage"], eur(e["deal"]["amount_eur"]), R["result"]["ctx"].crm.rep_name(e["deal"]["owner_ae_id"]),
                         f"{e['attended']} of {e['registered']}", e["asked"], e["asked_pricing"]] for e in deals[:10]]))
        if len(deals) > 10:
            L.append(f"\nThe table shows the 10 largest of {len(deals)} deals.")
    L += ["", f"Deals where contacts registered and none attended: {len(m['deals_registered_only'])}, worth {eur(sum(e['deal']['amount_eur'] for e in m['deals_registered_only']))}. Their contacts get a note for the AE and the no-show nurture track, unless suppressed.",
          "Where several deals are open at one account, the largest is counted.", "", "## What attendees asked", ""]
    if m["topics"]:
        trs = []
        for t, n in m["topics"]:
            q, cat = m["topic_examples"][t]
            trs.append([t.replace("_", " "), n, f'"{q}"'])
        L.append(table(["Topic", "Questions", "An example, as asked"], trs))
    L += ["", "## Timing against the target", ""]
    if grp:
        ok = sum(1 for r in grp if r["within_target"] == "yes")
        L += [f"- Design target: AE and SDR tasks visible to the owner within {R['cfg']['clock']['target_working_hours']} working hours of the event end.",
              f"- {ok} of {len(grp)} such tasks met it ({pct(ok, len(grp))}). The tasks that missed were created from the later attendance file, which lands on the next working day at {R['cfg']['clock']['late_arrival_time']}, or were moved to a later day by the SDR cap.",
              f"- The slowest took {max(float(r['working_hours']) for r in grp):.1f} working hours."]
    L += ["", "## What needs a person", "",
          f"- {len(m['review'])} registrants are held in the review queue (personal email, weak company match, shared domain or a gap in the enrichment table). {m['review_high']} of them have a best guess with an open deal and engaged attendance."]
    return "\n".join(L) + "\n"


def outcomes_report(R):
    A = R["outcomes"]
    cf = R["counterfactual"]
    mc = R["cfg"]["outcomes"]["min_cell"]

    def verdict(d, other):
        pt, lo, hi = d
        if math.isnan(lo):
            return "the interval could not be computed"
        if lo > 0:
            return f"the score ranks better than {other} on this data (difference {pt:+.3f}, interval {lo:+.3f} to {hi:+.3f})"
        if hi < 0:
            return f"the score ranks worse than {other} on this data (difference {pt:+.3f}, interval {lo:+.3f} to {hi:+.3f})"
        return f"no clear difference from {other} (difference {pt:+.3f}, interval {lo:+.3f} to {hi:+.3f} includes zero)"
    L = ["# Outcomes: simulated meetings", "",
         f"{SYN} The meetings are simulated. The generator gave each person a hidden interest and a hidden chance of a meeting. It raised that chance a little for engaged attendees whose follow-up was queued fast and quoted something they said. The backtest below can only find what was planted, and it cannot say anything about real events.", "",
         "## How the meeting rates were set", "",
         "- The rates in the tables below follow from settings in the generator, not from observation. Each category has a planted base chance, people with no fit were given none, and no-shows were given a quarter of an attendee's chance. The table by category and the table by band therefore mostly read those settings back.",
         "- The base chances were raised after the first run produced 31 meetings from 875 people, which was too few for any cell. The reason was sample size. The ranking results of that first run were visible when the settings were changed, so the settings are not independent of what this page shows.",
         "- Nothing on this page is a finding about webinar follow-up. The page shows that the report and the interval arithmetic work, and which way the score comparison came out on this generated data.", "",
         "## Meetings against the base rate", "",
         f"Base rate: {A['base']['meetings']} simulated meetings from {A['base']['n']} people ({p1(A['base']['rate'])}, 95% interval {ci(A['base'])}). A cell with fewer than {mc} people is marked too small.", ""]
    rows = [[CAT_LABEL.get(r["label"], r["label"]), r["n"], r["meetings"], p1(r["rate"]), ci(r), "too small" if r["too_small"] else ""] for r in A["by_category"]]
    L.append(table(["Category assigned by the pipeline", "People", "Meetings", "Rate", "95% interval", "Note"], rows))
    L += ["", "## By engagement band", ""]
    rows = [[r["label"], r["n"], r["meetings"], p1(r["rate"]), ci(r), f"{r['rate'] / A['base']['rate']:.1f} times the base rate" if A["base"]["rate"] else "", "too small" if r["too_small"] else ""] for r in A["by_band"]]
    L.append(table(["Band", "People", "Meetings", "Rate", "95% interval", "Against the base rate", "Note"], rows))
    L += ["", "Band none is a registrant who did not attend. Band low is an attendee with a score below 35.", "", "## Does the engagement score rank meetings better than attended yes or no?", "",
          "The measure is the chance that a person who booked a meeting is ranked above one who did not (0.5 is a coin flip, 1.0 is perfect). The interval comes from 400 resamples of the people.", ""]
    ra, rr, rt = A["auc_all"], A["auc_routable"], A["auc_routable_attendees"]
    L.append(table(["Group", "People", "Meetings", "Score", "Attended yes or no", "Share watched", "Asked a question"],
                   [["All registrants", ra["n"], ra["meetings"], f"{ra['auc_score']:.3f}", f"{ra['auc_attended']:.3f}", f"{ra['auc_share_watched']:.3f}", f"{ra['auc_asked_question']:.3f}"],
                    ["Routable categories", rr["n"], rr["meetings"], f"{rr['auc_score']:.3f}", f"{rr['auc_attended']:.3f}", f"{rr['auc_share_watched']:.3f}", f"{rr['auc_asked_question']:.3f}"],
                    ["Attendees in routable categories", rt["n"], rt["meetings"], f"{rt['auc_score']:.3f}", "0.500 (all attended)", f"{rt['auc_share_watched']:.3f}", f"{rt['auc_asked_question']:.3f}"]]))
    L += ["", f"- Over all registrants, {verdict(ra['diff_score_minus_attended'], 'attended yes or no alone')}.",
          f"- Over the routable categories, {verdict(rr['diff_score_minus_attended'], 'attended yes or no alone')}.",
          f"- Among attendees only, {verdict(rt['diff_score_minus_share_watched'], 'share watched alone')}.",
          "- The generator ties interest to attendance, watch time, questions and poll answers, with noise in each. A score that adds the signals can only gain from the parts that carry interest. A gain here would partly restate the generator.", ""]
    L += ["## Fast, relevant follow-up", "",
          "Engaged attendees (score 35 or more) who got a task from a person, split by whether the AE or SDR task was visible within the design target. The effect was planted small, so the comparison mixes the planted effect with category mix and chance.", ""]
    e = A["engaged_human"]
    L.append(table(["Group", "People", "Meetings", "Rate", "95% interval", "Note"],
                   [[v["label"], v["n"], v["meetings"], p1(v["rate"]), ci(v), "too small" if v["too_small"] else ""] for v in (e["fast"], e["slow"], e["none"], e["csm_or_other"])]))
    sm = [f"{r['label']} ({r['n']})" for r in A["by_category"] + A["by_band"] if r["too_small"]]
    L += ["", "## Where the numbers are too small", ""]
    L.append(f"- Cells under {mc} people: " + (", ".join(sm) if sm else "none") + ".")
    L.append(f"- The queued-later group has {e['slow']['n']} people and {e['slow']['meetings']} meetings. Any difference from the fast group could be chance.")
    L.append(f"- {A['base']['meetings']} meetings in total is small. No cell supports a claim about a real programme.")
    if cf:
        L += ["", "## What the score changes in routing", "",
              f"With the score removed from routing (every attendee counts as engaged), {cf['changed']} of {R['totals']['registrants']} people would be routed differently, and {cf['moved_into_sdr']} would move into an SDR task. SDR tasks would go from {cf['sdr_tasks_base']} to {cf['sdr_tasks_alt']}."]
    return "\n".join(L) + "\n"


def validation_report(R):
    V = R["validation"]
    m = V["match"]
    qg = V["queue_guess"]
    ca = V["classification_accuracy"]
    conf = V["confusion"]
    L = ["# Validation against the answer key", "", SYN + " The answer key records what was planted. The pipeline never reads it. This page does.", "",
         "## Intake", "",
         f"- Planted malformed rows: {V['defects_planted']}. Rejected with the planted reason: {V['defects_rejected_right_reason']}. Rejected with another reason: {V['defects_rejected_other_reason']}. Missed: {V['defects_missed']}. Good rows rejected: {V['good_rows_rejected']}.",
         f"- Internal staff planted: {V['internal_planted']}. Dropped correctly: {V['internal_dropped_right']}. Dropped wrongly: {V['internal_dropped_wrong']}.",
         f"- Duplicates: {V['dup_true_pairs']} pairs of rows belong to one person. {V['dup_pairs_merged']} were merged. {V['dup_pairs_wrong']} pairs of rows from different people were merged wrongly (two people with one name and one company, only one of whom attended).", "",
         "## Matching", "",
         f"- {m['registrants']} people. {m['matched']} were attached to an account, {m['queued']} went to the review queue and {m['unmatched']} had a business domain with no account.",
         f"- Attached correctly: {m['matched_right']} of {m['matched']} ({pct(m['matched_right'], m['matched'])}).",
         f"- By method: domain {m.get('matched_domain_right', 0)} of {m.get('matched_domain', 0)}, domain then name {m.get('matched_domain+name_right', 0)} of {m.get('matched_domain+name', 0)}, name only {m.get('matched_name_right', 0)} of {m.get('matched_name', 0)} ({pct(m.get('matched_name_right', 0), m.get('matched_name', 0))}).",
         f"- Of the {m['true_account_business_domain']} people who really belong to an account and used a business address, {m['true_account_business_domain_matched_right']} were attached to it ({pct(m['true_account_business_domain_matched_right'], m['true_account_business_domain'])}).",
         f"- The review queue showed a best guess for {qg['with_guess']} people. The guess was the right account for {qg['guess_right']} ({pct(qg['guess_right'], qg['with_guess'])}).",
         f"- {V['queue_true_open_deal_people']} people who really sit on an open deal were held in the review queue instead of reaching the AE. That is the cost of never attaching a weak match.", ""]
    if V["match_wrong_examples"]:
        L.append("Wrong attachments:")
        L.append("")
        L.append(table(["Person", "Method", "Attached to", "Real account"], [[a.replace("|", " / "), b, c, d] for a, b, c, d in V["match_wrong_examples"]]))
        L.append("")
    en = R["enrichment"]
    gaps = sum(1 for e in R["events"].values() for r in e["review"] if r["cls"]["reason"].startswith("unknown_enrichment_gap"))
    L += ["## Enrichment", "",
          f"- Lookups made: {en['lookups']}, one for each business-domain registrant with no account. Lookups avoided because the account was already known: {en['avoided']}.",
          f"- A build that looked up every business-domain registrant would make {en['lookups'] + en['avoided']} lookups. Not enriching known accounts avoids {pct(en['avoided'], en['lookups'] + en['avoided'])} of them.",
          f"- {gaps} registrants stayed unknown because the stand-in table had no row, or no industry, or no employee count. They are in the review queue with the gap named.", ""]
    unk = [rec for b in R["result"]["webinars"].values() for rec in b["recs"] if rec["cls"]["category"] == "unknown"]
    unk_att = [rec for rec in unk if rec["reg"]["attended"]]
    unk_eng = [rec for rec in unk_att if rec["eng"]["band"] in ("high", "medium")]
    unk_q = [rec for rec in unk_att if rec["reg"]["question"]]
    L += ["## Classification", "",
          f"- {ca['unknown']} of {m['registrants']} people stayed unknown and wait for a person. {len(unk_att)} of them attended, {len(unk_eng)} were engaged (score 35 or more) and {len(unk_q)} asked a question. The review queue has no owner, no task and no clock in this build, so none of them gets a follow-up until a person works the queue.",
          f"- {ca['classified']} people got a category and {ca['right']} of them were right ({pct(ca['right'], ca['classified'])}). The rules and the generator use the same definitions (open deal, customer, target, size band, competitor code, student keyword), so this figure checks for coding slips. It is not a measure of accuracy on real registrants.",
          f"- Competitors: {V['competitor'].get('competitors_found', 0)} of {V['competitor'].get('competitors', 0)} found. False competitor flags: {V['competitor'].get('false_competitor', 0)}.",
          f"- Question topic by keyword: {V['topic'].get('topic_right', 0)} of {V['topic'].get('with_question', 0)} right.", "", "Real category (rows) against the category assigned (columns):", ""]
    cols = CATS
    trs = []
    for t in CATS:
        trs.append([CAT_LABEL[t]] + [conf.get((t, p), 0) for p in cols])
    L.append(table(["Real \\ assigned"] + [CAT_LABEL[c].replace("Contact on an open deal", "Open deal").replace("Unknown, held for a person", "Unknown") for c in cols], trs))
    s = V["suppression"]
    L += ["", "## Suppression", "",
          f"- Do-not-contact: {s.get('planted_dnc_applied', 0)} of {s.get('planted_dnc', 0)} applied.",
          f"- Open escalation: {s.get('planted_escalation_applied', 0)} of {s.get('planted_escalation', 0)} applied.",
          f"- Recent touch by the same team: {s.get('planted_recent_touch_same_team_applied', 0)} of {s.get('planted_recent_touch_same_team', 0)} applied. {s.get('same_team_not_applicable', 0)} of the others got only a nurture track, which the touching team does not own, so nothing changed.",
          f"- Recent touch by marketing for a person whose follow-up is a sales task, planted so that the task still goes out: {s.get('other_team_kept_sales_task', 0)} of {s.get('planted_recent_touch_other_team', 0)} kept the task. {s.get('other_team_lost_nurture_only', 0)} lost only the nurture track, as designed.",
          f"- Recent touch older than the window, planted not to suppress: {s.get('planted_recent_touch_old_wrongly_suppressed', 0)} of {s.get('planted_recent_touch_old', 0)} suppressed.",
          f"- People with nothing planted who were suppressed: {s.get('planted_none_wrongly_suppressed', 0)} of {s.get('planted_none', 0)}.", ""]
    return "\n".join(L) + "\n"


def key_figures(R):
    A, V, T = R["outcomes"], R["validation"], R["timing"]
    m = V["match"]
    ca = V["classification_accuracy"]
    e = A["engaged_human"]
    rows = [("registrations_in", R["totals"]["rows_in"]), ("registrants_after_cleanup", R["totals"]["registrants"]), ("attended", R["totals"]["attended"]),
            ("rejected_rows", R["totals"]["rejected"]), ("internal_dropped", R["totals"]["internal"]),
            ("tasks_for_a_named_person", sum(v for k, v in R["routes"].items() if "Task" in k)), ("ae_tasks", R["routes"].get("Task for the deal's AE", 0)),
            ("sdr_tasks", R["routes"].get("Task for the SDR", 0)), ("csm_tasks", R["routes"].get("Task for the CSM", 0)),
            ("enrichment_lookups_made", R["enrichment"]["lookups"]), ("enrichment_lookups_avoided", R["enrichment"]["avoided"]),
            ("matched", m["matched"]), ("matched_right", m["matched_right"]), ("matched_name_only", m.get("matched_name", 0)), ("matched_name_only_right", m.get("matched_name_right", 0)),
            ("queued_for_review", m["queued"]), ("classified", ca["classified"]), ("classified_right", ca["right"]), ("unknown", ca["unknown"]),
            ("target_tasks", T["n"]), ("target_tasks_within", T["within"]), ("target_tasks_within_clock_hours", T["clock_within"]), ("target_tasks_within_but_queued_in_last_hour", T["last_hour_within"]), ("median_working_hours", f"{T['median_wh']:.2f}"),
            ("simulated_meetings", A["base"]["meetings"]), ("base_rate_percent", f"{100 * A['base']['rate']:.1f}"),
            ("auc_score_all", f"{A['auc_all']['auc_score']:.3f}"), ("auc_attended_all", f"{A['auc_all']['auc_attended']:.3f}"),
            ("fast_n", e["fast"]["n"]), ("fast_meetings", e["fast"]["meetings"]), ("slow_n", e["slow"]["n"]), ("slow_meetings", e["slow"]["meetings"])]
    return rows


def worked_example(R, inputs_dir, out_dir):
    """Follows one attendee on an open deal from the export row to the task and the timing row."""
    import csv
    result = R["result"]
    regs = {r["person_key"]: r for r in csv.DictReader(open(out_dir / "registrants.csv", encoding="utf-8"))}
    tasks = [t for t in csv.DictReader(open(out_dir / "crm_tasks.csv", encoding="utf-8")) if t["kind"] == "ae_task" and t["status"] == "open"]
    cands = [(float(regs[t["person_key"]]["score"]), t["task_key"], t) for t in tasks
             if regs[t["person_key"]]["question"] and regs[t["person_key"]]["match_method"] == "domain" and not regs[t["person_key"]]["suppression"]
             and any(x["person_key"] == t["person_key"] and x["kind"] == "ae_task" and x["within_target"] == "yes" for x in R["timing_rows"])]
    cands.sort(key=lambda x: (-x[0], x[1]))
    t = cands[0][2] if cands else sorted(tasks, key=lambda t: t["task_key"])[0]
    pick = (t, regs[t["person_key"]])
    t, r = pick
    export = [x for x in open(inputs_dir / f"export_{r['webinar_id']}.csv", encoding="utf-8").read().split("\n") if x.split(",")[0] == r["reg_ids"].split(";")[0]]
    timing = [x for x in open(out_dir / "timing.csv", encoding="utf-8").read().split("\n") if x.startswith(f"{r['webinar_id']},{r['person_key']},ae_task")]
    return {"export_line": export[0] if export else "", "registrant_line": [x for x in open(out_dir / "registrants.csv", encoding="utf-8").read().split("\n") if x.startswith(f"{r['webinar_id']},{r['person_key']},")][0],
            "task_line": [x for x in open(out_dir / "crm_tasks.csv", encoding="utf-8").read().split("\n") if x.startswith(t["task_key"] + ",")][0], "timing_line": timing[0] if timing else "", "task": t, "reg": r}


def timing_report(R):
    cfg = R["cfg"]
    T = R["timing"]
    rows = R["timing_rows"]
    L = ["# Timing: event end to follow-up queued", "",
         f"{SYN} The clock is simulated. Working hours are Monday to Friday, {cfg['clock']['work_start']} to {cfg['clock']['work_end']}. The export lands {cfg['clock']['export_lag_minutes']} minutes after the event ends and the pipeline runs on arrival. "
         f"The later attendance reconciliation lands at {cfg['clock']['late_arrival_time']} on the next working day. Working hours are counted until the task is visible to its owner, so a task queued overnight counts from the next opening.", "",
         f"Design target: AE and SDR tasks visible within {cfg['clock']['target_working_hours']} working hours of the event end. This is a target, not a measured result.", ""]
    trs = []
    for wid in R["result"]["webinars"]:
        g = [r for r in rows if r["webinar_id"] == wid and r["target_group"] == "yes"]
        ok = [r for r in g if r["within_target"] == "yes"]
        wh = sorted(float(r["working_hours"]) for r in g)
        med = wh[len(wh) // 2] if wh else 0
        trs.append([wid, len(g), len(ok), pct(len(ok), len(g)), f"{med:.2f}", f"{max(wh):.2f}" if wh else "0.00"])
    trs.append(["all three", T["n"], T["within"], pct(T["within"], T["n"]), f"{T['median_wh']:.2f}", f"{T['max_wh']:.2f}"])
    L.append(table(["Webinar", "AE and SDR tasks", "Within target", "Share", "Median working hours", "Slowest working hours"], trs))
    L += ["", "## Two plainer views of the same tasks", "",
          f"- In clock hours, with no pause overnight, {T['clock_within']} of {T['n']} tasks ({pct(T['clock_within'], T['n'])}) were queued within {cfg['clock']['target_working_hours']} hours of the event end. The working-hours count above is higher because the clock stops overnight.",
          f"- {T['last_hour_within']} of the {T['within']} tasks that met the target were queued after {T['last_hour_from']}, in the last hour of the working day. Their owner had at most an hour of the working day left to act on them. An event that ends near the close of the working day has all its first-run tasks queued in that last hour. They count as fast although they would be seen the next morning.",
          "- Visible means queued where the owner can see it. It does not mean read or acted on. Nobody acts on a task in this build.", ""]
    L += ["## By task type", ""]
    L.append(table(["Task type", "Tasks", "Within target", "Share"], [[k, v["n"], v["within"], pct(v["within"], v["n"])] for k, v in T["by_kind"].items()]))
    late_keys = {l["key"] for l in R["result"]["store"].log if l["run_id"].endswith("2_late") and l["action"] == "created"}
    late = [r for r in rows if r["target_group"] == "yes" and f"{r['person_key']}|{r['team']}" in late_keys]
    cap_moved = [r for r in rows if r["kind"] == "sdr_task" and r["queued_at"][:10] > r["event_end"][:10] and f"{r['person_key']}|{r['team']}" not in late_keys]
    late_miss = sum(1 for r in late if r["within_target"] == "no")
    cap_miss = sum(1 for r in cap_moved if r["within_target"] == "no")
    L += ["", "## Why tasks miss the target", "",
          f"- {len(late)} AE and SDR tasks were first created from the later attendance file, because the first export showed the person as a no-show or had not yet listed them. {late_miss} of them missed the target.",
          f"- {len(cap_moved)} SDR tasks were moved to a later working day by the daily cap of {cfg['routing']['sdr_daily_cap']} tasks per SDR. {cap_miss} of them missed the target. The clock stops overnight, so a move to the next morning costs about half an hour of working time and only longer moves miss. Overflow is ranked by engagement score.",
          f"- Nurture tracks are queued in a batch at {cfg['clock']['nurture_batch_time']} on the next working day. {T['n_nurture']} nurture items were queued this way.", ""]
    return "\n".join(L) + "\n"
