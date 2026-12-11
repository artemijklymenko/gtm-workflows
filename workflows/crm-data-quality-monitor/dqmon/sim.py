"""The 45-day simulation. Three worlds share the same arrivals: A no monitor, B automatic fixes only, C the full monitor."""
from datetime import date, timedelta
from pathlib import Path

from . import digest as dg
from . import dups, fixes, merge, score
from .crmio import (load_arrivals, load_decisions, load_edits, load_state, apply_arrival)
from .ledger import Ledger
from .scan import Router, fid, scan_fields

WORLDS = {"A": dict(fixes=False, people=False), "B": dict(fixes=True, people=False), "C": dict(fixes=True, people=True)}
WORLD_NAMES = {"A": "No monitor", "B": "Automatic fixes only", "C": "Full monitor"}


def load_inputs(inputs_dir, quarantine):
    st = load_state(inputs_dir, quarantine)
    return st, load_arrivals(inputs_dir, quarantine), load_edits(inputs_dir, quarantine), load_decisions(inputs_dir, quarantine)


class World:
    def __init__(self, key, cfg, rules, base, arrivals, edits, decisions, keep_digests=False):
        self.key, self.cfg, self.rules = key, cfg, rules
        self.flags = WORLDS[key]
        self.state = base.copy()
        self.arrivals = {}
        for ev in arrivals:
            self.arrivals.setdefault(ev["date"], []).append(ev)
        self.edits = sorted(edits, key=lambda e: (e["earliest_day"], e["edit_id"]))
        self.decisions = {(d["object"], d["id_a"], d["id_b"]): d for d in decisions}
        self.ledger = Ledger()
        self.keep_digests = keep_digests
        self.daily, self.fix_log, self.edit_log, self.plans = [], [], [], {}
        self.approvals, self.applied, self.digest_files, self.events = [], [], [], []
        self.pairs_last, self.digest_stats = [], []
        self.edit_status = {e["edit_id"]: "pending" for e in self.edits}
        self.observer = None   # optional callable(day, state, current_findings), used by tests

    # ---- steps ----
    def apply_arrivals(self, day):
        n = 0
        for ev in self.arrivals.get(day, []):
            n += apply_arrival(self.state, ev, self.events)
        return n

    def apply_edits(self, day, prev_shown, causes):
        done = 0
        for e in self.edits:
            if self.edit_status[e["edit_id"]] != "pending" or e["earliest_day"] > day:
                continue
            f = fid(e["finding_rule"], e["finding_record"])
            if f not in prev_shown:
                continue
            tab = self.state.table(e["target_object"])
            row = tab.get(e["target_id"])
            if row is None or e["field"] not in row:
                self.edit_status[e["edit_id"]] = "skipped, target gone"
                continue
            before = row[e["field"]]
            row[e["field"]] = day.isoformat() if e["value"] == "TODAY" else e["value"]
            self.edit_status[e["edit_id"]] = "applied"
            self.edit_log.append({"day": day.isoformat(), "edit_id": e["edit_id"], "rule_id": e["finding_rule"], "record": e["finding_record"],
                                  "target": f"{e['target_object']} {e['target_id']}", "field": e["field"], "before": before, "after": row[e["field"]]})
            causes["edit"].add(f)
            done += 1
        return done

    def decide_and_merge(self, day, causes):
        merges = 0
        for pid in sorted(self.plans):
            p = self.plans[pid]
            if p["status"] != "proposed":
                continue
            d = self.decisions.get((p["object"], p["id_a"], p["id_b"]))
            if not d or day < date.fromisoformat(p["proposed_on"]) + timedelta(days=d["lag_days"]):
                continue
            self.approvals.append({"plan_id": pid, "object": p["object"], "id_a": p["id_a"], "id_b": p["id_b"], "decision": d["decision"],
                                   "decided_on": day.isoformat(), "decided_by": "admin (scripted)"})
            if d["decision"] == "rejected":
                p["status"] = "rejected"
                continue
            p["status"] = "approved"
            tab = self.state.table(p["object"])
            if p["id_a"] not in tab or p["id_b"] not in tab:
                p["status"] = "withdrawn"
                continue
            plan = merge.make_plan(self.state, p["object"], p["id_a"], p["id_b"], p["score"])
            snap = merge.snapshot(self.state, plan)
            dnc = merge.dnc_before(self.state, plan)
            merge.apply_plan(self.state, plan)
            problems = merge.check_merge(self.state, plan, dnc)
            if problems:
                merge.restore(self.state, snap, plan)
                p["status"] = "blocked"
            else:
                p["status"] = "applied"
                merges += 1
                causes["merge"].update((plan["id_a"], plan["id_b"]))
            self.applied.append({"day": day.isoformat(), "plan_id": pid, "object": plan["object"], "survivor": plan["survivor"],
                                 "absorbed": plan["absorbed"], "contacts_moved": len(plan["moves"]["contacts"]),
                                 "deals_moved": len(plan["moves"]["deals"]), "enrolments_moved": len(plan["moves"]["enrolments"]),
                                 "dnc_before": str(dnc).lower(), "dnc_after": self.state.table(plan["object"]).get(plan["survivor"], {}).get("do_not_contact", ""),
                                 "check": "passed" if not problems else "blocked: " + "; ".join(problems[:3])})
        return merges

    def update_plans(self, day, pairs):
        likely = {}
        for p in pairs:
            if p["tier"] == "likely":
                likely[merge.plan_id(p["object"], p["a"], p["b"])] = p
        for pid, p in likely.items():
            cur = self.plans.get(pid)
            if cur and cur["status"] in ("applied", "rejected", "approved", "blocked"):
                continue
            plan = merge.make_plan(self.state, p["object"], p["a"], p["b"], p["score"])
            row = {"plan_id": pid, "object": p["object"], "id_a": plan["id_a"], "id_b": plan["id_b"], "score": p["score"],
                   "survivor": plan["survivor"], "absorbed": plan["absorbed"], "survivor_reason": plan["survivor_reason"],
                   "field_winners": plan["field_winners"], "lost_values": plan["lost_values"], "moves": plan["moves"], "flags": plan["flags"],
                   "proposed_on": cur["proposed_on"] if cur else day.isoformat(), "status": "proposed"}
            self.plans[pid] = row
        for pid, cur in self.plans.items():
            if cur["status"] == "proposed" and pid not in likely:
                cur["status"] = "withdrawn"

    def run(self):
        cfg, rules = self.cfg, self.rules
        prev_shown, quiet = set(), 0
        for i, day in enumerate(cfg["dates"], 1):
            causes = {"edit": set(), "merge": set()}
            self.apply_arrivals(day)
            merges = edits = 0
            if self.flags["people"]:
                edits = self.apply_edits(day, prev_shown, causes)
                merges = self.decide_and_merge(day, causes)
            f1 = scan_fields(self.state, cfg, rules, day)
            fixed = []
            if self.flags["fixes"]:
                log = fixes.apply_auto_fixes(self.state, f1, day, rules)
                self.fix_log += log
                f2 = scan_fields(self.state, cfg, rules, day) if log else f1
                ids2 = {f["finding_id"] for f in f2}
                fixed = [f for f in f1 if f["finding_id"] not in ids2]
            else:
                f2 = f1
                log = []
            router = Router(self.state)
            dfind, pairs = dups.dup_findings(self.state, cfg, rules, router.revops)
            current = f2 + dfind
            before = set(self.ledger.open_ids)
            self.ledger.update(day, current, fixed, causes)
            new_today = len([f for f in current if f["finding_id"] not in before and self.ledger.rows[f["finding_id"]]["episode_start"] == day.isoformat()])
            if self.flags["people"]:
                self.update_plans(day, pairs)
                entries, prev_shown = dg.build(day, self.ledger, rules, self.state, cfg)
                self.digest_stats.append({"day": day.isoformat(), "owners": len(entries), "findings_shown": sum(len(e["shown"]) for e in entries.values()),
                                          "findings_hidden": sum(e["hidden"] for e in entries.values())})
                if self.keep_digests:
                    for owner, e in entries.items():
                        name = self.state.users.get(owner, {}).get("name", owner)
                        self.digest_files.append((f"{day.isoformat()}/{owner}.md", dg.render(day, owner, name, e, rules, self.state, cfg["digest"]["group_min"])))
            sc = score.compute(self.state, current, rules, cfg)
            self.daily.append({"day": day.isoformat(), "n": i, "overall": sc["overall"], "accounts": sc["accounts"]["score"],
                               "contacts": sc["contacts"]["score"], "deals": sc["deals"]["score"],
                               "open_findings": sum(1 for f in current if rules[f["rule_id"]]["counts_in_score"]),
                               "new_findings": new_today, "auto_fixes": len(log), "owner_fixes": edits, "merges": merges,
                               "dirty_accounts": sc["accounts"]["dirty"], "dirty_contacts": sc["contacts"]["dirty"],
                               "dirty_deals": sc["deals"]["dirty"], "open_deals": sc["deals"]["records"]})
            self.current_last = current
            if self.observer:
                self.observer(day, self.state, current)
            self.pairs_last = pairs
        return self


def run_worlds(cfg, rules, base, arrivals, edits, decisions, keep_digests=True, observer=None):
    """`observer` (tests only) is called after each day of world C as observer(day, state, findings)."""
    out = {}
    for k in ("A", "B", "C"):
        w = World(k, cfg, rules, base, arrivals, edits, decisions, keep_digests=(keep_digests and k == "C"))
        if k == "C":
            w.observer = observer
        out[k] = w.run()
    return out
