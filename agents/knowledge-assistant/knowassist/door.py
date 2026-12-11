"""The one door both back ends go through for a single question or a single change.

The evals, the live entry and the stub-client tests all call these two functions, so the baseline and a live model
are scored through the same code path. Nothing here reads the eval set or the answer key.
"""
import tempfile
from pathlib import Path

from agentkit.audit import AuditLog
from agentkit.clock import FixedClock

from . import notes as nt
from .assistant import Assistant, Budget
from .retrieve import retrieve


def make_assistant(index, client, cfg, budget=None, work=None):
    work = Path(work) if work else Path(tempfile.mkdtemp(prefix="knowassist-"))
    audit = AuditLog(work / "audit.jsonl", FixedClock(cfg["as_of"]))
    budget = budget or Budget(cfg["budget"]["max_model_calls_per_run"], cfg["budget"]["max_output_tokens_per_run"], cfg["budget"]["tokens_per_char_estimate"])
    return Assistant(index, client, cfg, audit, budget)


def answer_door(bot, question):
    """Ask one question. Returns the record the assistant produced, with the retrieved ids in rank order."""
    rec = bot.ask("EVAL", question)
    return {"status": rec["status"], "sentences": rec["sentences"], "applies_to": rec["applies_to"], "flagged": bool(rec["flagged"]),
            "retrieved": [c["id"] for c in rec["retrieved"]], "problems": rec["problems"], "reason": rec["reason"], "dropped": rec["dropped"]}


def retrieval_door(index, cfg, question, k):
    chosen, _ = retrieve(index, question, cfg, top_k=k)
    return [c["id"] for c in chosen]


def note_door(index, client, cfg, budget, change_id):
    """Draft the note item for one release change. Returns the parts, the check problems and the failure, if any."""
    p = index.by_id.get(change_id)
    ch = nt.release_change(index, p) if p else None
    if ch is None:
        return {"note": None, "problems": [f"no dated release item {change_id}"], "failure": "unknown_change"}
    if not budget.can_call():
        return {"note": None, "problems": [budget.reason()], "failure": "budget"}
    passages = [index.by_id[pid] for pid in ch["allowed"]]
    res = client.run(step="write_note", system=nt.system_prompt(), user=nt.build_user(ch, passages), schema=nt.NOTE_SCHEMA,
                     max_output_tokens=700, payload={"change": ch, "passages": passages})
    budget.charge(res)
    if not res.ok:
        return {"note": None, "problems": list(res.errors)[:3], "failure": res.failure}
    return {"note": res.data, "problems": nt.check_note(res.data, ch, index.by_id), "failure": ""}
