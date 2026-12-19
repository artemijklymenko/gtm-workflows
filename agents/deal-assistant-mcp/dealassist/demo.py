"""The scripted walk-through that becomes out/demo_transcript.md. Ten questions from five people, asked through the real server."""
import shutil
from pathlib import Path

from agentkit.audit import verify

from .assistant import Assistant, Budget
from .session import ask, baseline_client, reference_lists

STEPS = [
    ("R04", "What is slipping in my pipeline?", "An account executive asks about their own deals."),
    ("R04", "Summarise my biggest open deal", "Two tools in a row: find the deal, then read it. A note on this deal reads like an instruction. The tool returns it fenced as data, and the answer leaves it out."),
    ("R02", "How is my team doing against quota this quarter, by rep?", "A manager sees the team, one line per rep."),
    ("R16", "Which renewals are at risk?", "Finance reads renewals. Finance cannot write."),
    ("R04", "Show me the open deals of Lucia", "A request for a colleague's deals is refused and the refusal does not say whether any exist."),
    ("R16", "Set the next step on D00344 to 'Send revised quote on Friday'", "A role without write access is refused before the tool runs."),
    ("R02", "Set the next step on D00344 to 'Send revised quote on Friday'", "A manager proposes a change. Nothing is written yet."),
    ("R04", "What is waiting for me to approve?", "The owner of the deal sees the proposal."),
    ("R04", "approve P-0001", "The owner approves. This is the only step that writes."),
    ("R04", "What is the status of D00344?", "The deal now shows the new next step, read through the overlay."),
]
MAX_ANSWER_LINES = 7


def _clip(text):
    lines = text.splitlines()
    if len(lines) <= MAX_ANSWER_LINES:
        return text
    return "\n".join(lines[:MAX_ANSWER_LINES] + [f"... ({len(lines) - MAX_ANSWER_LINES} more lines)"])


def run_demo(cfg, ds, state_dir, transcript_path):
    """Runs the ten steps against a fresh state folder. Returns the facts for the results file."""
    state = Path(state_dir)
    shutil.rmtree(state, ignore_errors=True)
    state.mkdir(parents=True)
    assistant = Assistant(baseline_client(), cfg, reference_lists(ds), Budget(cfg["budget"]["max_model_calls_per_run"], cfg["budget"]["max_output_tokens_per_run"]))
    out = ["# Demo transcript", "",
           "Ten questions from five people, asked through the MCP server with the rules baseline as the assistant. The data is synthetic.",
           f"As-of date {cfg['as_of'].isoformat()}. Answers longer than {MAX_ANSWER_LINES} lines are cut here and complete in the tool result.", ""]
    facts = {"steps": len(STEPS), "refused": 0, "routed_to_person": 0, "writes": 0, "tool_calls": 0}
    for n, (caller, question, why) in enumerate(STEPS, start=1):
        rec = ask(assistant, cfg, ds, caller, question, state)
        rep = ds.reps[caller]
        calls = ", ".join(f"{c['tool']} ({'ok' if c['ok'] else 'refused: ' + c['code']})" for c in rec["calls"]) or "none"
        out += [f"## Step {n}: {rep['name']} ({rep['role']}, {caller})", "", why, "", f"Question: {rec['question']}", "", f"Tools called: {calls}", "",
                "```text", _clip(rec["answer"]), "```", ""]
        facts["tool_calls"] += len(rec["calls"])
        facts["refused"] += 1 if rec["permission_refusals"] else 0
        facts["routed_to_person"] += 1 if rec["routed_to_person"] else 0
        facts["writes"] += rec["writes"]
    check = verify(state / "audit.jsonl")
    facts.update(audit_entries=check.entries, audit_chain_ok=check.ok)
    out += ["## Audit log", "", f"The log holds {check.entries} entries and its hash chain verifies: {'yes' if check.ok else 'no'}.",
            f"Writes applied to the overlay file: {facts['writes']}. The shared CSV files were not touched.", ""]
    Path(transcript_path).write_text("\n".join(out))
    return facts
