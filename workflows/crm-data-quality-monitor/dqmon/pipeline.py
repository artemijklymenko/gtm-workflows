"""The monitor run (no answer key) and the writers for its outputs."""
import csv
import json
import shutil
from pathlib import Path

from . import crmio, sim
from .config import dirs, load_config
from .rules import load_rules

FINDING_COLS = ["finding_id", "rule_id", "object", "record", "score_object", "score_record", "severity", "owner", "first_seen", "episode_start", "last_seen", "episodes",
                "status", "closed_on", "closed_by", "detail"]
FIX_COLS = ["day", "rule_id", "object", "record", "field", "before", "after"]
EDIT_COLS = ["day", "edit_id", "rule_id", "record", "target", "field", "before", "after"]
PLAN_COLS = ["plan_id", "object", "id_a", "id_b", "score", "survivor", "absorbed", "survivor_reason", "proposed_on", "status", "flags",
             "contacts_moving", "deals_moving", "enrolments_moving", "lost_values", "field_winners"]
APPROVAL_COLS = ["plan_id", "object", "id_a", "id_b", "decision", "decided_on", "decided_by"]
APPLIED_COLS = ["day", "plan_id", "object", "survivor", "absorbed", "contacts_moved", "deals_moved", "enrolments_moved", "dnc_before",
                "dnc_after", "check"]
SCORE_COLS = ["world", "day", "n", "overall", "accounts", "contacts", "deals", "open_findings", "new_findings", "auto_fixes", "owner_fixes", "merges"]
PAIR_COLS = ["object", "id_a", "id_b", "score", "tier", "name", "domain", "city", "country", "phone", "email", "account", "email_local"]


def run_monitor(cfg, inputs_dir, keep_digests=True, observer=None):
    """Reads inputs only. Returns (worlds, quarantine rows, rules)."""
    rules = load_rules()
    q = []
    base, arrivals, edits, decisions = sim.load_inputs(inputs_dir, q)
    worlds = sim.run_worlds(cfg, rules, base, arrivals, edits, decisions, keep_digests=keep_digests, observer=observer)
    return worlds, q, rules, base


def plan_rows(w):
    rows = []
    for pid in sorted(w.plans):
        p = w.plans[pid]
        rows.append({"plan_id": pid, "object": p["object"], "id_a": p["id_a"], "id_b": p["id_b"], "score": p["score"], "survivor": p["survivor"],
                     "absorbed": p["absorbed"], "survivor_reason": p["survivor_reason"], "proposed_on": p["proposed_on"], "status": p["status"],
                     "flags": ";".join(p["flags"]), "contacts_moving": len(p["moves"]["contacts"]), "deals_moving": len(p["moves"]["deals"]),
                     "enrolments_moving": len(p["moves"]["enrolments"]),
                     "lost_values": json.dumps(p["lost_values"], sort_keys=True),
                     "field_winners": json.dumps({k: v["value"] for k, v in p["field_winners"].items()}, sort_keys=True)})
    return rows


def write_outputs(cfg, worlds, quarantine, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    c = worlds["C"]
    rows = [c.ledger.rows[k] for k in sorted(c.ledger.rows, key=lambda k: (c.ledger.rows[k]["first_seen"], k))]
    crmio.write_csv(out / "findings.csv", FINDING_COLS, rows)
    crmio.write_csv(out / "auto_fixes.csv", FIX_COLS, c.fix_log)
    crmio.write_csv(out / "owner_edits_applied.csv", EDIT_COLS, c.edit_log)
    crmio.write_csv(out / "merge_plans.csv", PLAN_COLS, plan_rows(c))
    crmio.write_csv(out / "merge_approvals.csv", APPROVAL_COLS, c.approvals)
    crmio.write_csv(out / "merges_applied.csv", APPLIED_COLS, c.applied)
    sc = []
    for k in ("A", "B", "C"):
        for r in worlds[k].daily:
            sc.append(dict(r, world=k))
    crmio.write_csv(out / "score_daily.csv", SCORE_COLS, sc)
    crmio.write_csv(out / "digest_stats.csv", ["day", "owners", "findings_shown", "findings_hidden"], c.digest_stats)
    crmio.write_csv(out / "quarantine.csv", ["file", "line", "reason", "row"], quarantine)
    pairs = []
    for p in sorted(worlds["B"].pairs_last, key=lambda p: (p["object"], p["a"], p["b"])):
        pairs.append({"object": p["object"], "id_a": p["a"], "id_b": p["b"], "score": p["score"], "tier": p["tier"],
                      **{k: p["components"].get(k, "") for k in ("name", "domain", "city", "country", "phone", "email", "account", "email_local")}})
    crmio.write_csv(out / "dup_scores.csv", PAIR_COLS, pairs)
    dg = out / "digests"
    if dg.exists():
        shutil.rmtree(dg)
    for rel, text in c.digest_files:
        p = dg / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
