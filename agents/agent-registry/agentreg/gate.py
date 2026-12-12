"""The policy gate: check every agent against policy.yaml using the manifest and the evidence.

Each violation names the agent, the rule and what to fix. `known_violations` in the policy is the only way a
violation is tolerated, and each entry carries a reason.

Protects against: an agent merged with a missing approval setting, an eval bar moved after its results, a status
it has not earned, or run-time code that reads its own answer key.
Does not protect against: behaviour the manifest and the evidence do not show.
"""
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from agentreg import evidence

FIX = {
    "manifest-valid": "Correct the manifest so agentkit.manifest accepts it.",
    "eval-declared": "Declare evals.cases_path, evals.pass_bar and evals.scorecard_path before the first run, and do not change the bar afterwards.",
    "write-approval": "Set approval to 'required' or 'auto-logged' on the write tool.",
    "high-tier-approval": "Set approval to 'required' on every write tool, or lower the risk tier with a reason.",
    "budget-set": "Set budget.max_calls_per_run and budget.max_output_tokens_per_run, and keep the live caps at or below them.",
    "never-read-declared": "Add the folder to data_never_read.",
    "no-forbidden-reads": "Move the read into a module that generates inputs, validates or reports accuracy, or remove it.",
    "status-live": "Record a live scorecard that meets the declared bar, or set the status back to assisted.",
    "status-assisted": "Run the agent so that a person decides at least one proposal and commit the log, or set the status to shadow.",
    "status-evidence": "Record the missing evidence (a baseline scorecard, and for assisted the adversarial cases in it), or lower the declared status.",
    "prompts-fenced": "Add the prompt file for the step, and put untrusted text through the fence function.",
    "audit-chain": "Find the first broken line in version control and re-run from there.",
}


@dataclass(frozen=True)
class Violation:
    agent: str
    rule: str
    message: str

    @property
    def fix(self):
        return FIX[self.rule]

    def line(self):
        return f"{self.agent}: {self.rule}: {self.message} Fix: {self.fix}"


def load_policy(path=None):
    p = Path(path) if path else Path(__file__).resolve().parent.parent / "policy.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _rule_for_problem(problem):
    if "a write tool needs approval" in problem or re.search(r"tool .*: approval must be", problem):
        return "write-approval"
    if "high risk agent needs approval" in problem:
        return "high-tier-approval"
    if "budget" in problem:
        return "budget-set"
    if re.search(r"evals|pass_bar|cases_path|scorecard", problem):
        return "eval-declared"
    return "manifest-valid"


COMPARABLE_BAR_KEYS = ("overall", "by_step", "by_tag")


def _same_bar(declared, carried):
    """The part of the declared bar that agentkit.evals.scorecard stores (overall, by_step, by_tag) equals the stored bar.

    Field level bars (for example a precision) are not stored in a scorecard, so they cannot be compared here.
    """
    if not isinstance(carried, dict):
        return True
    for key in COMPARABLE_BAR_KEYS:
        if key not in declared:
            continue
        val = declared[key]
        if isinstance(val, dict):
            got = carried.get(key)
            if not isinstance(got, dict) or any(got.get(k) != v for k, v in val.items()):
                return False
        elif carried.get(key) != val:
            return False
    return True


def human_decisions(ev, policy):
    """Decisions by a person: audit events of the decision kinds, else queue proposals decided by a named person."""
    events = set(policy["human_decision_events"])
    n = sum(c for log in ev["audit_logs"] for e, c in log["events"].items() if e in events)
    if n:
        return n
    return sum(1 for p in ev["queue"] if p["status"] in ("approved", "executed", "rejected") and p["decided_by"] not in (None, "", "auto", "system"))


def live_problem(ev):
    """Why the live evidence does not earn live-with-approval, or None when it does.

    A scorecard alone proves nothing, since anyone can type one. It must sit beside the record of a completed run
    (recording.jsonl and run_summary.json, which only the shared live runner writes) and carry the declared bar.
    """
    sc = ev["live"]["scorecard"]
    if not sc:
        return "no recorded live scorecard"
    if not ev["live"]["run_record"]:
        return "the live scorecard has no record of a completed run beside it (recording.jsonl and run_summary.json)"
    declared = (ev["raw"].get("evals") or {}).get("pass_bar") if isinstance(ev["raw"].get("evals"), dict) else None
    if isinstance(declared, dict) and (not isinstance(sc.get("pass_bar"), dict) or not _same_bar(declared, sc.get("pass_bar"))):
        return "the live scorecard was scored against a different bar than the one declared in agent.yaml"
    if sc.get("verdict") != "pass":
        return f"the live scorecard verdict is {sc.get('verdict')}"
    if not all(c.get("ok") for c in sc.get("checks") or []):
        return "a check in the live scorecard failed"
    return None


def live_meets_bar(ev):
    return live_problem(ev) is None


def check_agent(ev, policy):
    """The list of violations for one agent's evidence (from evidence.collect)."""
    name, raw, v = ev["name"], ev["raw"], []

    def add(rule, msg):
        v.append(Violation(name, rule, msg))

    for problem in ev["problems"]:
        add(_rule_for_problem(problem), problem + ".")
    if not raw and not ev["problems"]:
        add("manifest-valid", "agent.yaml is missing or empty.")

    # eval bar: the scorecard must carry the declared bar
    ev_decl = raw.get("evals") if isinstance(raw.get("evals"), dict) else {}
    base = ev["scorecard"]["baseline"]
    if base and isinstance(ev_decl.get("pass_bar"), dict) and not _same_bar(ev_decl["pass_bar"], base.get("pass_bar")):
        add("eval-declared", f"the scorecard {ev['scorecard']['source']} was scored against a different bar than the one declared in agent.yaml.")

    # budget: the live caps may not exceed the declared budget
    b = raw.get("budget") if isinstance(raw.get("budget"), dict) else {}
    caps = ev["live"]["caps"]
    if isinstance(caps["max_calls"], int) and isinstance(b.get("max_calls_per_run"), int) and caps["max_calls"] > b["max_calls_per_run"]:
        add("budget-set", f"the live config allows {caps['max_calls']} calls and the manifest budget is {b['max_calls_per_run']}.")
    if isinstance(caps["max_output_tokens_per_run"], int) and isinstance(b.get("max_output_tokens_per_run"), int) \
            and caps["max_output_tokens_per_run"] > b["max_output_tokens_per_run"]:
        add("budget-set", f"the live config allows {caps['max_output_tokens_per_run']} output tokens and the manifest budget is {b['max_output_tokens_per_run']}.")

    # declared never-read folders
    never = {str(x).strip().rstrip("/") for x in raw.get("data_never_read") or [] if isinstance(x, str)}
    need = []
    if ev["cases_dir"]:
        need.append(ev["cases_dir"])
    if ev["has_answer_dir"]:
        need.append("answer")
    for folder in need:
        if folder not in never:
            add("never-read-declared", f"data_never_read does not name {folder}/.")

    # run-time reads
    for hit in ev["scan"]["forbidden_reads"]:
        add("no-forbidden-reads", f"run-time code names a folder it must not read ({hit}).")
    for bad in ev["scan"]["unparseable"]:
        add("no-forbidden-reads", f"a source file could not be scanned ({bad}).")

    # status
    status = raw.get("status")
    if status == "live-with-approval" and live_problem(ev):
        add("status-live", f"status is live-with-approval but {live_problem(ev)}.")
    if status in ("assisted", "live-with-approval") and human_decisions(ev, policy) == 0:
        add("status-assisted", f"status is {status} but no run shows a person deciding a proposal.")

    # a declared status needs the evidence of the tiers up to it that the rules above do not already check
    if status in ("shadow", "assisted", "live-with-approval"):
        from agentreg import promotion
        need = {"S2"} if status == "shadow" else {"S2", "A3"}
        for c in promotion.conditions(ev, [], policy):
            if c["id"] in need and not c["met"]:
                add("status-evidence", f"status is {status} but the condition {c['id']} is not met: {c['text']} ({c['evidence']}).")

    # prompts
    steps = [s.get("step") for s in raw.get("model_steps") or [] if isinstance(s, dict)]
    for step in steps:
        if not any(p.startswith(str(step)) for p in ev["prompts"]):
            add("prompts-fenced", f"model step {step} has no prompt file in prompts/.")
    if steps and not ev["scan"]["fence_used"]:
        add("prompts-fenced", "the code never uses a fence function or tag pair for untrusted text.")
    for hit in ev["scan"]["joined_requests"]:
        add("prompts-fenced", f"a model request is built from a joined string ({hit}).")

    # audit chain
    for log in ev["audit_logs"]:
        if log["chained"] and not log["ok"]:
            add("audit-chain", f"{log['path']} does not verify ({log['reason']}).")
        elif not log["chained"] and not log["ok"]:
            add("audit-chain", f"{log['path']} is unreadable ({log['reason']}).")
    return v


def split_known(violations, policy):
    """(new violations, known violations, stale known entries)."""
    known = {(k["agent"], k["rule"]) for k in policy.get("known_violations") or []}
    new = [x for x in violations if (x.agent, x.rule) not in known]
    tolerated = [x for x in violations if (x.agent, x.rule) in known]
    present = {(x.agent, x.rule) for x in violations}
    stale = sorted(k for k in known if k not in present)
    return new, tolerated, stale


def check_all(root, policy=None):
    """(evidence list, violations) for every agent folder under root/agents."""
    policy = policy or load_policy()
    evs = [evidence.collect(f, policy) for f in evidence.agent_folders(root)]
    out = []
    for e in evs:
        out += check_agent(e, policy)
    return evs, out
