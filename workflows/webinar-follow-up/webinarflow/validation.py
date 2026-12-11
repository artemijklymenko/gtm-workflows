"""Compares pipeline output with the answer key. This module may read answer/. The pipeline never imports it."""
import collections
from pathlib import Path

from .common import read_csv, pct


def load_truth(answer_dir):
    answer_dir = Path(answer_dir)
    return {"rows": {r["reg_id"]: r for r in read_csv(answer_dir / "registrant_truth.csv")}, "defects": read_csv(answer_dir / "defects.csv")}


def validate(result, answer_dir):
    T = load_truth(answer_dir)
    rows = T["rows"]
    V = {}
    # intake defects
    rej = {}
    for built in result["webinars"].values():
        for r in built["intake"]["rejects"]:
            rej[r["reg_id"]] = r["reason_code"]
    planted = {d["reg_id"]: d["reason_code"] for d in T["defects"]}
    V["defects_planted"] = len(planted)
    V["defects_rejected_right_reason"] = sum(1 for k, v in planted.items() if rej.get(k) == v)
    V["defects_rejected_other_reason"] = sum(1 for k, v in planted.items() if k in rej and rej[k] != v)
    V["defects_missed"] = sum(1 for k in planted if k not in rej)
    V["good_rows_rejected"] = sum(1 for k in rej if k not in planted)
    internal_truth = {k for k, r in rows.items() if r["truth_category"] == "internal"}
    dropped = {r["reg_id"] for b in result["webinars"].values() for r in b["intake"]["internal"]}
    V["internal_planted"], V["internal_dropped_right"], V["internal_dropped_wrong"] = len(internal_truth), len(internal_truth & dropped), len(dropped - internal_truth)
    # dedupe: pair level
    same_pairs_found = wrong_pairs = 0
    persons_rows = collections.defaultdict(list)
    for k, r in rows.items():
        if k in planted or r["truth_category"] == "internal":
            continue
        persons_rows[r["person_id"]].append(k)
    true_pairs = sum(len(v) * (len(v) - 1) // 2 for v in persons_rows.values())
    for built in result["webinars"].values():
        for rec in built["recs"]:
            ids = [i for i in rec["reg"]["reg_ids"] if i in rows]
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    if rows[ids[i]]["person_id"] == rows[ids[j]]["person_id"]:
                        same_pairs_found += 1
                    else:
                        wrong_pairs += 1
    V["dup_true_pairs"], V["dup_pairs_merged"], V["dup_pairs_wrong"] = true_pairs, same_pairs_found, wrong_pairs
    # matching, per registrant, truth from the first reg id
    stats = collections.Counter()
    conf = collections.Counter()
    wrong_matches = []
    comp = collections.Counter()
    sup = collections.Counter()
    topic = collections.Counter()
    q_has_guess = q_guess_right = 0
    queue_open_deal_truth = 0
    for wid, built in result["webinars"].items():
        for rec in built["recs"]:
            ids = [i for i in rec["reg"]["reg_ids"] if i in rows]
            t = rows[ids[0]]
            m, cls = rec["match"], rec["cls"]
            truth_acc = t["true_account_id"]
            stats["registrants"] += 1
            if m["status"] == "matched":
                stats["matched"] += 1
                ok = m["account_id"] == truth_acc
                stats["matched_right" if ok else "matched_wrong"] += 1
                stats[f"matched_{m['method']}"] += 1
                stats[f"matched_{m['method']}_right"] += int(ok)
                if not ok:
                    wrong_matches.append((rec["person_key"], m["method"], m["account_id"], truth_acc or t["true_company_code"]))
            elif m["status"] == "queue":
                stats["queued"] += 1
                if m["guess_account_id"]:
                    q_has_guess += 1
                    q_guess_right += int(m["guess_account_id"] == truth_acc)
            else:
                stats["unmatched"] += 1
            if truth_acc and t["domain_kind"] in ("primary", "alt", "group"):
                stats["true_account_business_domain"] += 1
                stats["true_account_business_domain_matched_right"] += int(m["status"] == "matched" and m["account_id"] == truth_acc)
            if truth_acc and rec["follow_up"].startswith("held_for_review") and t["truth_category"] == "open_deal":
                queue_open_deal_truth += 1
            conf[(t["truth_category"], cls["category"])] += 1
            if t["truth_category"] == "competitor":
                comp["competitors"] += 1
                comp["competitors_found"] += int(cls["category"] == "competitor")
            elif cls["category"] == "competitor":
                comp["false_competitor"] += 1
            ps = t["planted_suppression"]
            if ps in ("dnc", "escalation", "recent_touch_same_team"):
                want = {"dnc": "do_not_contact", "escalation": "open_escalation", "recent_touch_same_team": "recent_touch"}[ps]
                sup[f"planted_{ps}"] += 1
                sup[f"planted_{ps}_applied"] += int(rec["suppression"] == want)
                if ps == "recent_touch_same_team" and rec["suppression"] != want:
                    sup["same_team_not_applicable"] += int(rec["follow_up"].startswith("nurture"))
            elif ps in ("recent_touch_other_team", "recent_touch_old", "none"):
                sup[f"planted_{ps}"] += 1
                sup[f"planted_{ps}_wrongly_suppressed"] += int(rec["suppression"] != "")
                if ps == "recent_touch_other_team":
                    sup["other_team_kept_sales_task"] += int(not any("recent_touch" in a["kind"] for a in rec["actions"]))
                    sup["other_team_lost_nurture_only"] += int(rec["suppression"] == "recent_touch")
            if t["true_question_topic"] and rec["reg"]["question"]:
                topic["with_question"] += 1
                topic["topic_right"] += int(rec["topic"] == t["true_question_topic"])
    V["match"] = dict(stats)
    V["match_wrong_examples"] = wrong_matches
    V["queue_guess"] = {"with_guess": q_has_guess, "guess_right": q_guess_right}
    V["queue_true_open_deal_people"] = queue_open_deal_truth
    V["confusion"] = dict(conf)
    V["competitor"] = dict(comp)
    V["suppression"] = dict(sup)
    V["topic"] = dict(topic)
    V["classification_accuracy"] = classification_accuracy(conf)
    return V


def classification_accuracy(conf):
    classified = sum(v for (t, p), v in conf.items() if p != "unknown")
    right = sum(v for (t, p), v in conf.items() if p != "unknown" and t == p)
    total = sum(v for (t, p), v in conf.items())
    unknown = sum(v for (t, p), v in conf.items() if p == "unknown")
    return {"classified": classified, "right": right, "unknown": unknown, "total": total}
