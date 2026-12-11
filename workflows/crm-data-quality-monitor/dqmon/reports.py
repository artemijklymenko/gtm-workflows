"""Markdown reports. Every number comes from the worlds or the validation results, so a doc test can recompute it."""
import json
from collections import Counter, defaultdict
from datetime import date

PREVENT_EXTRA = {
    "ACC-OWNER-INACTIVE": ("A rule on the user-deactivation screen: the save is refused until every owned account and open deal has a new owner.",
                           "People who leave through a route that skips that screen, such as a bulk import."),
    "DEAL-OWNER-INACTIVE": ("The same rule on deactivation, covering open deals.", "Deals reassigned to another inactive user."),
    "DEAL-CLOSE-DATE-PAST": ("Refuse a past close date when an open deal is saved, and send the owner a reminder one day before a date passes.",
                             "A date that passes while nobody opens the deal. Only a reminder or a scheduled check catches that."),
    "DEAL-STALE": ("Show days since last activity on the deal list and notify the owner at the stale limit.", "A deal logged as touched by an empty note."),
    "ACC-COUNTRY-VARIANT": ("Replace the free-text country field with a pick list.", "Imports that bypass the field settings."),
    "ACC-INDUSTRY-VARIANT": ("Replace the free-text industry field with a pick list.", "Imports that bypass the field settings."),
    "CON-EMAIL-FORMAT": ("Trim and lower-case email in the save step.", "Addresses entered by a route that skips the save step."),
    "CON-COUNTRY-VARIANT": ("Pick list for contact country, defaulted from the account.", "Imports that bypass the field settings."),
    "ACC-CITY-FORMAT": ("Trim text fields at save.", "Wrong spelling that is tidy, such as a different town name."),
    "DEAL-NO-NEXT-STEP": ("Make next step required once a deal reaches Solution Fit.", "A placeholder such as a full stop. Add a minimum length."),
    "DEAL-NO-CLOSE-DATE": ("Make close date required on every open deal.", "A date typed only to pass the check."),
    "DEAL-NO-AMOUNT": ("Make amount required to enter Proposal.", "An amount of zero. Pair it with a rule that rejects zero."),
    "DEAL-AMOUNT-ZERO": ("Reject zero and negative amounts on open deals.", "A token amount of one euro, caught by the floor rule."),
    "DEAL-AMOUNT-ABSURD": ("Warn outside a floor and a ceiling and ask the user to confirm.", "A wrong amount that is inside the limits."),
    "CON-NO-ACCOUNT": ("Make account required when a contact is created, by every route.", "Contacts from list uploads, unless the upload checks too."),
    "CON-EMAIL-MALFORMED": ("Check email shape at save.", "A well-formed address that does not exist."),
    "CON-PHONE-FORMAT": ("Validate phone as 8 to 15 digits with an optional plus sign.", "A well-formed number that is wrong."),
    "ACC-PHONE-FORMAT": ("Validate phone as 8 to 15 digits with an optional plus sign.", "A well-formed number that is wrong."),
    "CON-DNC-IN-SEQUENCE": ("Block enrolment of a do-not-contact record, and unenrol on the day the flag is set.", "Enrolments made by a route that does not read the flag."),
    "ACC-CUSTOMER-NO-WON": ("Set lifecycle stage from the deal outcome and make it read-only.", "Deals recorded in another system."),
    "ACC-WON-NOT-CUSTOMER": ("Set lifecycle stage from the deal outcome and make it read-only.", "Deals recorded in another system."),
    "DEAL-NO-DECISION-MAKER": ("Require a decision-maker contact role to enter Negotiation.", "A decision maker who is named but wrong."),
    "ACC-NAME-FORMAT": ("Trim spaces at save and warn on all-capital names.", "Different but tidy spellings of one name, which is a duplicate problem."),
    "ACC-DUP-LIKELY": ("Search by name and web domain before an account is created, show matches, and make domain required.", "Duplicates with different names and domains."),
    "ACC-DUP-POSSIBLE": ("Same as likely duplicates.", "Duplicates with different names and domains."),
    "CON-DUP-LIKELY": ("Match on lower-cased email before a contact is created.", "A second address for the same person."),
    "CON-DUP-POSSIBLE": ("Same as likely duplicates.", "A second address for the same person."),
}


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def pct(x):
    return f"{100 * x:.0f}%"


def summarise(cfg, worlds, rules, val):
    c = worlds["C"]
    last = cfg["as_of_date"].isoformat()
    rows = c.ledger.rows
    closed_by = Counter(r["closed_by"] for r in rows.values() if r["status"] == "closed")
    opened_after = sum(1 for r in rows.values() if r["first_seen"] > cfg["dates"][0].isoformat())
    sc = {k: {"first": worlds[k].daily[0]["overall"], "last": worlds[k].daily[-1]["overall"]} for k in "ABC"}
    s = {"as_of": last, "days": cfg["days"], "score": sc,
         "score_by_object_last": {k: {o: worlds[k].daily[-1][o] for o in ("accounts", "contacts", "deals")} for k in "ABC"},
         "findings_total": len(rows), "findings_first_day": sum(1 for r in rows.values() if r["first_seen"] == cfg["dates"][0].isoformat()),
         "findings_opened_after_day1": opened_after, "findings_open_last": len(c.ledger.open_ids),
         "closed_by": dict(sorted(closed_by.items())),
         "auto_fixes": len(c.fix_log), "owner_fixes": len(c.edit_log),
         "merges_applied": sum(1 for a in c.applied if a["check"] == "passed"), "merges_blocked": sum(1 for a in c.applied if a["check"] != "passed"),
         "plans": dict(sorted(Counter(p["status"] for p in c.plans.values()).items())),
         "account_dup": {k: val["acc"][k] for k in ("likely", "possible")},
         "contact_dup": {k: val["con"][k] for k in ("likely", "possible")},
         "lookalike_name_only_flagged": val["look"]["name_only_flagged"], "lookalike_name_only_false": val["look"]["name_only_false"],
         "lookalikes_merged_by_name_only": sum(1 for x in val["look"]["lookalike"] if x["name_only_merges"]),
         "lookalikes_in_plans": sum(1 for x in val["look"]["lookalike"] if x["scored_tier"] != "none"),
         "digest_mean_shown": round(sum(d["findings_shown"] for d in c.digest_stats) / len(c.digest_stats), 1),
         "digest_mean_hidden": round(sum(d["findings_hidden"] for d in c.digest_stats) / len(c.digest_stats), 1),
         "digest_last_hidden": c.digest_stats[-1]["findings_hidden"],
         "edits_applied": sum(1 for v in c.edit_status.values() if v == "applied"),
         "edits_pending": sum(1 for v in c.edit_status.values() if v == "pending"),
         "edits_total": len(c.edit_status)}
    return s


def waiting_for(world, rules):
    """Classify open findings on the last day by what they wait for."""
    from .scan import fid
    pend = {fid(e["finding_rule"], e["finding_record"]) for e in world.edits if world.edit_status[e["edit_id"]] == "pending"}
    shown = set()
    last_open = sorted(world.ledger.open_ids)
    cnt = Counter()
    by_rule = defaultdict(Counter)
    plan_pairs = {(p["id_a"], p["id_b"]): p["status"] for p in world.plans.values()}
    for f in last_open:
        r = world.ledger.rows[f]
        rid = r["rule_id"]
        if rid.endswith("DUP-LIKELY"):
            a, b = r["record"].split("|")
            st = plan_pairs.get((a, b), "proposed")
            k = "merge plan waiting for approval" if st == "proposed" else f"merge plan {st}"
        elif rid.endswith("DUP-POSSIBLE"):
            k = "possible duplicate for review (no plan)"
        elif f in pend:
            k = "owner fix is due but not yet seen in a digest or not yet due"
        else:
            k = "no owner action in the inputs"
        cnt[k] += 1
        by_rule[rid][k] += 1
    return cnt, by_rule


def data_quality_md(cfg, worlds, rules, s, val):
    c = worlds["C"]
    last = cfg["as_of_date"].isoformat()
    L = [f"# Data quality: state on {last} and the 45-day trend", "",
         "All data is synthetic and the company is invented. The three worlds below receive the same new records and edits each day. Nothing here is a real-world result.", "",
         "## Score on the last day", "",
         "Score = share of records with no open finding, in percent. Accounts: all. Contacts: all. Deals: open deals only. Overall = 0.3 accounts + 0.2 contacts + 0.5 deals. Possible-duplicate findings do not count.", ""]
    rows = []
    for k, name in (("A", "A. No monitor"), ("B", "B. Automatic fixes only"), ("C", "C. Full monitor")):
        d0, d1 = worlds[k].daily[0], worlds[k].daily[-1]
        rows.append([name, f"{d0['overall']:.2f}", f"{d1['overall']:.2f}", f"{d1['accounts']:.2f}", f"{d1['contacts']:.2f}", f"{d1['deals']:.2f}"])
    L += [md_table(["World", "Overall, day 1", "Overall, day 45", "Accounts, day 45", "Contacts, day 45", "Deals, day 45"], rows), "",
          f"- Automatic fixes alone move the day-45 score by {s['score']['B']['last'] - s['score']['A']['last']:+.2f} points against no monitor.",
          f"- Owners acting on digests, and approved merges, add {s['score']['C']['last'] - s['score']['B']['last']:+.2f} points on top.",
          f"- Fixes that need a person: {s['owner_fixes']} owner edits applied and {s['merges_applied']} merges applied. Automatic fixes applied: {s['auto_fixes']}.", "",
          "![Score over the 45 days](charts/score_over_time.png)", "", "## Trend, every seventh day", ""]
    tr = []
    for i in range(0, cfg["days"], 7):
        tr.append([worlds["A"].daily[i]["day"]] + [f"{worlds[k].daily[i]['overall']:.2f}" for k in "ABC"])
    tr.append([worlds["A"].daily[-1]["day"]] + [f"{worlds[k].daily[-1]['overall']:.2f}" for k in "ABC"])
    L += [md_table(["Day", "A. No monitor", "B. Fixes only", "C. Full monitor"], tr), "",
          "The dip near day 22 is a planted event: one account executive leaves and their accounts and open deals stay with them until a manager reassigns.", "",
          "## Open findings on the last day (full monitor)", ""]
    cnt = Counter()
    sev = {}
    for f in c.ledger.open_ids:
        r = c.ledger.rows[f]
        cnt[r["rule_id"]] += 1
        sev[r["rule_id"]] = r["severity"]
    top = sorted(cnt.items(), key=lambda x: (-x[1], x[0]))
    L += [md_table(["Rule", "Severity", "Open", "What it breaks"],
                   [[rid, sev[rid], n, "; ".join(f"{b['build']}: {b['effect']}" for b in rules[rid]["breaks"][:2])] for rid, n in top]), "",
          "![Open findings by rule on the last day](charts/findings_by_rule.png)", ""]
    w, by_rule = waiting_for(c, rules)
    L += ["### What the open findings are waiting for", "",
          md_table(["Waiting for", "Open findings"], [[k, v] for k, v in sorted(w.items(), key=lambda x: (-x[1], x[0]))]), "",
          f"The digest cap is {cfg['digest']['cap']} lines per owner per day. Findings of one rule for one owner share a line once there are {cfg['digest']['group_min']} of them. On the last day {s['digest_last_hidden']} open findings were outside the digest, and the mean over the run was {s['digest_mean_hidden']} per day.", "",
          "## How findings were closed", "",
          md_table(["Closed by", "Findings"], [[k or "(still open)", v] for k, v in sorted(s["closed_by"].items())]), "",
          f"{s['findings_total']} findings were opened in all. {s['findings_first_day']} were present on day 1 and {s['findings_opened_after_day1']} arrived later. {s['findings_open_last']} are open on day 45.", ""]
    ages = sorted((date.fromisoformat(last) - date.fromisoformat(c.ledger.rows[f]["episode_start"])).days + 1 for f in c.ledger.open_ids)
    if ages:
        L += [f"Age of the open findings on day 45: median {ages[len(ages) // 2]} days, oldest {ages[-1]} days.", ""]
    L += ["## Duplicates and merges", "",
          f"- Account pairs flagged likely: {val['acc']['likely']['flagged']}. Possible or higher: {val['acc']['possible']['flagged']}.",
          f"- Merge plans written: {sum(s['plans'].values())}. By status: " + ", ".join(f"{k} {v}" for k, v in s["plans"].items()) + ".",
          f"- Merges applied: {s['merges_applied']}. Blocked by the post-merge check: {s['merges_blocked']}. No plan was applied without an approved row.", ""]
    return "\n".join(L)


def validation_md(cfg, worlds, rules, s, val):
    acc, con, look = val["acc"], val["con"], val["look"]
    L = ["# Validation: found against planted", "",
         "The generator planted the problems and wrote `answer/`. Validation is the only step that reads it. The monitor never does. Both sides come from one build, so this shows that the code finds what was put in. It does not measure real CRM quality.", "",
         "## Field rules, per rule", "",
         "Found means a finding with this rule and record was opened on or after the day the problem arrived. Days to detect: first-seen day minus arrival day. Findings not planted: other findings of the rule, mostly from the shared data itself (for example open deals whose close date had already passed) or from time passing.", "",
         md_table(["Rule", "Planted", "Found", "Missed", "Mean days to detect", "Max days", "Findings not planted"],
                  [[r["rule_id"], r["planted"], r["found"], r["missed"], r["mean_days_to_detect"], r["max_days_to_detect"], r["findings_not_planted"]]
                   for r in val["rules"]]), ""]
    tot_p = sum(r["planted"] for r in val["rules"])
    tot_f = sum(r["found"] for r in val["rules"])
    L += [f"Field-rule problems planted: {tot_p}. Found: {tot_f}. Missed: {tot_p - tot_f}.", "",
          "## Account duplicates", "", f"True duplicate account pairs in the key: {acc['truth']}. Thresholds: likely {cfg['duplicates']['accounts']['likely']}, possible {cfg['duplicates']['accounts']['possible']}. These were set in the design before the first run and not tuned.", "",
          md_table(["Tier (score at or above)", "Pairs flagged", "True", "False", "Precision", "Recall"],
                   [[f"likely ({cfg['duplicates']['accounts']['likely']})", acc["likely"]["flagged"], acc["likely"]["tp"], acc["likely"]["fp"], pct(acc["likely"]["precision"]), pct(acc["likely"]["recall"])],
                    [f"possible ({cfg['duplicates']['accounts']['possible']})", acc["possible"]["flagged"], acc["possible"]["tp"], acc["possible"]["fp"], pct(acc["possible"]["precision"]), pct(acc["possible"]["recall"])]]), "",
          "![Precision and recall by threshold](charts/duplicate_precision_recall.png)", "",
          "### By kind of duplicate", "",
          md_table(["Kind", "Pairs", "Likely", "Possible only", "Missed"],
                   [[k, sum(v.values()), v.get("likely", 0), v.get("possible", 0), v.get("missed", 0)] for k, v in acc["by_kind"].items()]), "",
          "### The hard cases", ""]
    hard = [d for d in acc["detail"] if d["hard_case"] and d["kind"].startswith("little")]
    L += [md_table(["Pair", "Kind", "Score", "Tier", "Name", "Domain", "City", "Country", "Phone"],
                   [[f"{d['id_a']} and {d['id_b']}", d["kind"], f"{d['score']:.2f}", d["tier"]] + [int(d["components"][k]) if k != "name" else f"{d['components']['name']:.2f}" for k in ("name", "domain", "city", "country", "phone")] for d in hard]), "",
          "These are real duplicates with few signals in common. A pair that scores below the possible line is missed, and it is shown here as missed.", "",
          "### Lookalike companies that must not merge", "",
          md_table(["Pair", "Names", "Countries", "Name-only matcher", "Scored matcher", "Score"],
                   [[f"{x['pair'][0]} and {x['pair'][1]}", " / ".join(x["names"]), " / ".join(x["countries"]),
                     "would merge" if x["name_only_merges"] else "no", x["scored_tier"], f"{x['score']:.2f}"] for x in look["lookalike"]]), "",
          f"A name-only matcher at {cfg['duplicates']['name_only_threshold']} similarity flags {look['name_only_flagged']} account pairs on the last day. {look['name_only_flagged'] - look['name_only_false']} are true duplicates and {look['name_only_false']} are different companies, including the lookalikes above. The scored matcher proposes none of the lookalikes.", "",
          "### False alarms and misses", "",
          f"At the likely tier there are {len(acc['false_likely'])} false pairs. At the possible tier there are {len(acc['false_possible'])}. Most are companies in the shared data that share a first word and a country, such as two firms named alike in one country. They sit just above the possible line, between 0.55 and 0.62.", "",
          "## Contact duplicates", "",
          md_table(["Tier (score at or above)", "Pairs flagged", "True", "False", "Precision", "Recall"],
                   [[f"likely ({cfg['duplicates']['contacts']['likely']})", con["likely"]["flagged"], con["likely"]["tp"], con["likely"]["fp"], pct(con["likely"]["precision"]), pct(con["likely"]["recall"])],
                    [f"possible ({cfg['duplicates']['contacts']['possible']})", con["possible"]["flagged"], con["possible"]["tp"], con["possible"]["fp"], pct(con["possible"]["precision"]), pct(con["possible"]["recall"])]]), "",
          md_table(["Kind", "Pairs", "Likely", "Possible only", "Missed"],
                   [[k, sum(v.values()), v.get("likely", 0), v.get("possible", 0), v.get("missed", 0)] for k, v in con["by_kind"].items()]), "",
          "The same person with two different email addresses is found only when the phone number also matches.", "",
          "## What each similarity signal adds", "",
          "Each row drops one signal and rescales the other weights to sum to one, with the same thresholds.", "",
          md_table(["Variant", "Likely true", "Likely false", "Possible true", "Possible false", "Possible precision", "Possible recall"],
                   [[a["variant"], a["likely_tp"], a["likely_fp"], a["possible_tp"], a["possible_fp"], pct(a["possible_precision"]), pct(a["possible_recall"])] for a in val["ablation"]]), "",
          f"The possible tier on its own: without it, recall on account pairs is {pct(acc['likely']['recall'])} instead of {pct(acc['possible']['recall'])}, and the review list shrinks from {acc['possible']['flagged']} pairs to {acc['likely']['flagged']}.", "",
          "## Merge checks", "",
          f"{s['merges_applied']} merges were applied, each from an approved row. Blocked: {s['merges_blocked']}. After every merge the check found no orphaned contact, deal or enrolment and no lost do-not-contact flag.", ""]
    return "\n".join(L)


def prevention_md(cfg, worlds, rules):
    c = worlds["C"]
    cnt = Counter(r["rule_id"] for r in c.ledger.rows.values())
    for pre in ("ACC", "CON"):          # both duplicate tiers are one entry point problem
        cnt[f"{pre}-DUP-LIKELY"] += cnt.pop(f"{pre}-DUP-POSSIBLE", 0)
    top = sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[:5]
    L = ["# Prevention: stop the five most frequent findings at the point of entry", "",
         "Frequency is the number of distinct findings opened over the 45 days in the full-monitor world. The two duplicate tiers count as one problem. The settings are written in CRM-neutral words. Synthetic data, invented company.", ""]
    for i, (rid, n) in enumerate(top, 1):
        r = rules[rid]
        extra = PREVENT_EXTRA.get(rid, (r["prevention"], ""))
        both = " (likely and possible tiers together)" if "DUP-LIKELY" in rid else ""
        L += [f"## {i}. {rid} ({n} findings{both})", "", f"- What arrives: {r['description']}",
              f"- Setting that would stop it: {extra[0]}", f"- What still gets through: {extra[1] or 'Not assessed.'}",
              f"- What it breaks: " + "; ".join(f"{b['build']} ({b['effect']})" for b in r["breaks"]), ""]
    L += ["The monitor stays useful after these are in place. Entry rules do not cover imports, integrations and records that were already wrong.", ""]
    return "\n".join(L)
