"""Scores the pipeline's maps and plans against the answer key. Only reports about accuracy read the answer folder."""
from collections import Counter, defaultdict

from .common import BUILD, read_csv
from .taxonomy import RELEVANT_ROLES


def load_truth(build=None):
    return {r["contact_id"]: r for r in read_csv((build or BUILD) / "answer" / "contacts_truth.csv")}


def _rate(k, n):
    return round(k / n, 4) if n else None


def validate(result, truth):
    """`result` is the dict from run_pipeline. Returns plain numbers and short lists for the report."""
    edges = {"given": Counter(), "inferred": Counter(), "inferred_ambiguous": Counter(), "inferred_single": Counter(), "assistant_given": Counter(), "assistant_inferred": Counter()}
    wrong_inferred = Counter()
    placed = unplaced_with_parent = removed_parent = 0
    for aid, amap in sorted(result["maps"].items()):
        for cid, p in sorted(amap["nodes"].items()):
            t = truth.get(cid)
            if not t:
                continue
            e = amap["parent"].get(cid)
            want = t["assistant_of"] or t["true_parent_id"]
            if e is None:
                if want and want in amap["nodes"]:
                    unplaced_with_parent += 1
                continue
            placed += 1
            if want and want not in amap["nodes"]:
                edges["given" if e["kind"] == "given" else "inferred"]["unanswerable"] += 1
                removed_parent += 1
                continue
            ok = e["parent"] == want
            keys = ["given" if e["kind"] == "given" else "inferred"]
            if e["kind"] == "inferred":
                keys.append("inferred_ambiguous" if e["ambiguous"] else "inferred_single")
            if e["assist"]:
                keys.append("assistant_given" if e["kind"] == "given" else "assistant_inferred")
            for k in keys:
                edges[k]["right" if ok else "wrong"] += 1
            if not ok and e["kind"] == "inferred":
                wrong_inferred[(t["true_function"], t["true_role"])] += 1
    lines = {k: {"right": v["right"], "wrong": v["wrong"], "accuracy": _rate(v["right"], v["right"] + v["wrong"]), "unanswerable": v["unanswerable"]} for k, v in edges.items()}
    # classification against the truth, by kind of title
    by_kind = defaultdict(Counter)
    never_bad = []
    for row in result["classifications"]:
        t = truth.get(row["contact_id"])
        if not t:
            continue
        ok = row["role"] == t["true_role"]
        by_kind[t["title_kind"]]["right" if ok else "wrong"] += 1
        by_kind["all"]["right" if ok else "wrong"] += 1
        if row["role"] == "budget_owner" and t["true_role"] in ("executive_assistant", "procurement_legal"):
            never_bad.append(row["contact_id"])
    kinds = {k: {"n": v["right"] + v["wrong"], "right": v["right"], "accuracy": _rate(v["right"], v["right"] + v["wrong"])} for k, v in sorted(by_kind.items())}
    # plan against the truth
    want = {1: "problem_owner", 2: None, 3: "executive_sponsor"}
    plan_hits = Counter()
    for t in result["touches"]:
        if t["kind"] != "entry" or t["status"] != "planned" or not t["seq"]:
            continue
        tr = truth.get(t["target_contact_id"])
        if not tr:
            continue
        plan_hits[(int(t["seq"]), "n")] += 1
        wanted = {"problem_owner": ("problem_owner",), "budget_owner": ("budget_owner", "executive_sponsor"), "technical_evaluator": ("technical_evaluator",),
                  "executive_sponsor": ("executive_sponsor",), "user": ("user", "problem_owner")}[t["target_role"]]
        if tr["true_role"] in wanted:
            plan_hits[(int(t["seq"]), "right")] += 1
    plan = {f"step{s}": {"n": plan_hits[(s, "n")], "right_role": plan_hits[(s, "right")], "accuracy": _rate(plan_hits[(s, "right")], plan_hits[(s, "n")])} for s in (1, 2, 3)}
    # step 1 against the true team size: the problem owner with the most people truly beneath them
    kids = defaultdict(list)
    for cid, t in truth.items():
        if t["true_parent_id"] and not t["assistant_of"]:
            kids[t["true_parent_id"]].append(cid)

    def true_size(cid, seen=None):
        seen = seen or {cid}
        n = 0
        for k in kids.get(cid, []):
            if k not in seen:
                seen.add(k)
                n += 1 + true_size(k, seen)
        return n
    team_n = team_ok = 0
    for aid, amap in sorted(result["maps"].items()):
        owners = [c for c in amap["nodes"] if c in truth and truth[c]["true_role"] == "problem_owner"]
        step1 = next((t for t in result["touches"] if t["account_id"] == aid and t["kind"] == "entry" and t["seq"] == 1 and t["status"] == "planned"), None)
        if len(owners) < 2 or not step1:
            continue
        best = max(true_size(c) for c in owners)
        team_n += 1
        team_ok += 1 if step1["target_contact_id"] in owners and true_size(step1["target_contact_id"]) == best else 0
    plan["step1_largest_true_team"] = {"accounts_with_two_or_more_owners": team_n, "hit": team_ok, "accuracy": _rate(team_ok, team_n)}
    # assistants: does the gate lead to the executive the assistant really serves
    gate_n = gate_ok = 0
    for t in result["touches"]:
        if t["via_assistant"] == "true" and t["status"] == "planned":
            gate_n += 1
            tr = truth.get(t["contact_id"])
            gate_ok += 1 if tr and tr["assistant_of"] == t["target_contact_id"] else 0
    # coverage against the truth roles of the same contacts
    agree = false_missing = false_covered = 0
    for row in result["coverage"]:
        amap = result["maps"][row["account_id"]]
        spec_needs = [r for r in (row["found"].split(";") if row["found"] else []) + (row["missing"].split(";") if row["missing"] else []) + [s.split("<-")[0] for s in (row["substituted"].split(";") if row["substituted"] else [])]]
        true_roles = {truth[c]["true_role"] for c in amap["nodes"] if c in truth}
        for role in spec_needs:
            said_missing = role in (row["missing"].split(";") if row["missing"] else []) or role in [s.split("<-")[0] for s in (row["substituted"].split(";") if row["substituted"] else [])]
            really_missing = role not in true_roles
            if said_missing == really_missing:
                agree += 1
            elif said_missing:
                false_missing += 1
            else:
                false_covered += 1
    cov = {"role_checks": agree + false_missing + false_covered, "agree": agree, "false_missing": false_missing, "false_covered": false_covered,
           "agreement": _rate(agree, agree + false_missing + false_covered)}
    return {"lines": lines, "placed_lines": placed, "contacts_with_a_true_parent_but_no_line": unplaced_with_parent, "lines_to_removed_contacts": removed_parent,
            "wrong_inferred_by_true_function_role": [{"function": f, "role": r, "count": n} for (f, r), n in sorted(wrong_inferred.items(), key=lambda kv: (-kv[1], kv[0]))],
            "role_vs_truth_by_title_kind": kinds, "never_budget_violations": never_bad, "plan_vs_truth": plan,
            "assistant_gate": {"n": gate_n, "right": gate_ok, "accuracy": _rate(gate_ok, gate_n)}, "coverage_vs_truth": cov}
