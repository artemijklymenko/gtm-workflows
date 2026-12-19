"""Validation against the answer key. This is the only module besides tests that reads answer/."""
import csv
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from pathlib import Path

from . import dups
from .scan import fid


def read_key(answer_dir):
    a = Path(answer_dir)
    rd = lambda n: list(csv.DictReader(open(a / n, newline="", encoding="utf-8")))
    return rd("planted_problems.csv"), rd("duplicate_pairs.csv")


def per_rule(planted, ledger_rows, rules):
    """Found against planted for every rule, using the findings ledger of the full monitor."""
    by_rule = defaultdict(list)
    for p in planted:
        by_rule[p["rule_id"]].append(p)
    planted_ids = {fid(p["rule_id"], p["record_id"]) for p in planted}
    rows = []
    for rid in sorted(rules):
        if "DUP" in rid:
            continue
        ps = by_rule.get(rid, [])
        found, lags, missed = 0, [], []
        for p in ps:
            row = ledger_rows.get(fid(rid, p["record_id"]))
            if row:
                found += 1
                lags.append((date.fromisoformat(row["first_seen"]) - date.fromisoformat(p["arrives"])).days)
            else:
                missed.append(p["record_id"])
        extra = sum(1 for r in ledger_rows.values() if r["rule_id"] == rid and r["finding_id"] not in planted_ids)
        rows.append({"rule_id": rid, "planted": len(ps), "found": found, "missed": len(ps) - found,
                     "mean_days_to_detect": round(sum(lags) / len(lags), 2) if lags else "", "max_days_to_detect": max(lags) if lags else "",
                     "findings_not_planted": extra, "missed_ids": ";".join(missed[:8])})
    return rows


def metrics(flagged, truth):
    tp = len(flagged & truth)
    fp = len(flagged) - tp
    prec = tp / len(flagged) if flagged else 1.0
    rec = tp / len(truth) if truth else 1.0
    return {"flagged": len(flagged), "tp": tp, "fp": fp, "precision": round(prec, 4), "recall": round(rec, 4)}


def pair_sets(key, obj):
    truth = {(r["id_a"], r["id_b"]) for r in key if r["object"] == obj and r["is_duplicate"] == "true"}
    kinds = {(r["id_a"], r["id_b"]): r for r in key if r["object"] == obj}
    return truth, kinds


def duplicate_eval(state, cfg, key, obj="account"):
    """Precision and recall at the likely and possible thresholds and over a sweep, on the state with no merges."""
    truth, kinds = pair_sets(key, obj)
    c = cfg["duplicates"]["accounts" if obj == "account" else "contacts"]
    fn = dups.account_pairs if obj == "account" else dups.contact_pairs
    floor = min(cfg["duplicates"]["sweep"]) if obj == "account" else 0.3
    pairs = {(p["a"], p["b"]): p for p in fn(state, cfg, floor=floor)}
    res = {"likely": metrics({k for k, p in pairs.items() if p["score"] >= c["likely"]}, truth),
           "possible": metrics({k for k, p in pairs.items() if p["score"] >= c["possible"]}, truth)}
    res["sweep"] = [dict(threshold=t, **metrics({k for k, p in pairs.items() if p["score"] >= t}, truth))
                    for t in cfg["duplicates"]["sweep"]]
    by_kind = defaultdict(Counter)
    detail = []
    for k, r in kinds.items():
        if r["is_duplicate"] != "true":
            continue
        if obj == "account":
            comps = dups.acct_components(dups.acct_sig(state.accounts[k[0]]), dups.acct_sig(state.accounts[k[1]]))
            sc = dups.combine(c["weights"], comps)
        else:
            comps = dups.con_components(dups.con_sig(state.contacts[k[0]]), dups.con_sig(state.contacts[k[1]]))
            sc = dups.combine(c["weights"], comps)
        tier = "likely" if sc >= c["likely"] else "possible" if sc >= c["possible"] else "missed"
        by_kind[r["kind"]][tier] += 1
        detail.append({"pair_id": r["pair_id"], "kind": r["kind"], "id_a": k[0], "id_b": k[1], "score": sc, "tier": tier,
                       "hard_case": r["hard_case"], "in_pair_list": (k in pairs), "components": comps})
    res["by_kind"] = {k: dict(v) for k, v in sorted(by_kind.items())}
    res["detail"] = sorted(detail, key=lambda d: d["pair_id"])
    res["false_possible"] = sorted(k for k, p in pairs.items() if p["score"] >= c["possible"] and k not in truth)
    res["false_likely"] = sorted(k for k, p in pairs.items() if p["score"] >= c["likely"] and k not in truth)
    res["truth"] = len(truth)
    res["pairs"] = pairs
    return res


def lookalike_eval(state, cfg, key):
    """Name-only matching against the scored matcher on the lookalike pairs and the natural near-name pairs."""
    truth, kinds = pair_sets(key, "account")
    acfg = cfg["duplicates"]["accounts"]
    name_only = {(p["a"], p["b"]) for p in dups.name_only_pairs(state, cfg)}
    look = sorted(k for k, r in kinds.items() if r["kind"] == "lookalike_different_company")
    out = {"name_only_flagged": len(name_only), "name_only_true": len(name_only & truth), "name_only_false": len(name_only - truth),
           "lookalike": []}
    for k in look:
        a, b = state.accounts[k[0]], state.accounts[k[1]]
        comps = dups.acct_components(dups.acct_sig(a), dups.acct_sig(b))
        sc = dups.combine(acfg["weights"], comps)
        out["lookalike"].append({"pair": k, "names": (a["name"], b["name"]), "countries": (a["country"], b["country"]),
                                 "name_only_merges": k in name_only, "score": sc, "components": comps,
                                 "scored_tier": "likely" if sc >= acfg["likely"] else "possible" if sc >= acfg["possible"] else "none"})
    return out


def ablation(state, cfg, key):
    """Drop one similarity signal at a time (weights rescaled to sum to one) and, separately, the possible tier."""
    truth, _ = pair_sets(key, "account")
    rows = []
    full_w = cfg["duplicates"]["accounts"]["weights"]
    variants = [("all five signals", None)] + [(f"without {s}", s) for s in full_w]
    for label, drop in variants:
        c2 = deepcopy(cfg)
        w = {k: (0.0 if k == drop else v) for k, v in full_w.items()}
        tot = sum(w.values())
        c2["duplicates"]["accounts"]["weights"] = {k: v / tot for k, v in w.items()}
        ps = {(p["a"], p["b"]): p["score"] for p in dups.account_pairs(state, c2, floor=0.0 + c2["duplicates"]["accounts"]["possible"])}
        lk = metrics({k for k, s in ps.items() if s >= cfg["duplicates"]["accounts"]["likely"]}, truth)
        po = metrics({k for k, s in ps.items() if s >= cfg["duplicates"]["accounts"]["possible"]}, truth)
        rows.append({"variant": label, "likely_tp": lk["tp"], "likely_fp": lk["fp"], "possible_tp": po["tp"], "possible_fp": po["fp"],
                     "possible_precision": po["precision"], "possible_recall": po["recall"]})
    return rows
