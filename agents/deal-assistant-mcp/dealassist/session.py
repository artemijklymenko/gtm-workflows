"""One signed-in person asking one question: builds the service and the MCP server for that caller and runs the assistant through the protocol."""
import shutil
import tempfile
from pathlib import Path

import anyio

from agentkit.model import BaselineClient

from .assistant import Assistant
from .baseline import compose_handler, plan_handler
from .server import build_server
from .service import DealService
from .toolbox import ProtocolToolbox

BASELINE_HANDLERS = {"plan": plan_handler, "compose": compose_handler}


def baseline_client():
    return BaselineClient(BASELINE_HANDLERS)


def reference_lists(ds):
    """Public reference data for the plan step: who the reps are and what the segments are called. No deal data."""
    roster = [{"id": r["rep_id"], "name": r["name"], "role": r["role"], "manager_id": r["manager_id"]} for _, r in sorted(ds.reps.items())
              if r["role"] in ("Account Executive", "Sales Manager", "VP Sales", "RevOps Lead", "Head of Finance")]
    return {"roster": roster, "segments": [{"id": k, "name": v} for k, v in sorted(ds.segments.items())]}


def count_state(state):
    """How much the run changed: applied overlay lines and proposals by status."""
    overlay = Path(state) / "overlay.jsonl"
    lines = len([x for x in overlay.read_text().splitlines() if x.strip()]) if overlay.is_file() else 0
    props = {}
    for f in sorted((Path(state) / "queue").glob("P-*.json")) if (Path(state) / "queue").is_dir() else []:
        import json
        st = json.loads(f.read_text())["status"]
        props[st] = props.get(st, 0) + 1
    return lines, props


def ask(assistant, cfg, ds, caller, question, state=None):
    """Answer one question as `caller`. With no `state` folder a temporary one is used and removed. Returns the assistant's record."""
    tmp = None
    if state is None:
        tmp = tempfile.mkdtemp(prefix="dealassist-")
        state = tmp
    try:
        service = DealService(cfg, ds, caller, Path(state))
        before_lines, _ = count_state(state)

        async def go():
            async with ProtocolToolbox(build_server(service)) as tb:
                rec = await assistant.answer(question, caller, tb)
                return rec, [c for c in tb.calls]
        try:
            rec, calls = anyio.run(go)
        except BaseExceptionGroup as group:           # the protocol client wraps errors raised inside it; hand the first one on unchanged
            first = group
            while isinstance(first, BaseExceptionGroup):
                first = first.exceptions[0]
            raise first from None
        lines, props = count_state(state)
        rec.update(writes=lines - before_lines, proposals=props, audit_ok=service.audit.verify().ok if service.audit.path.is_file() else True)
        return rec
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def make_assistant(client, cfg, ds, budget=None):
    return Assistant(client, cfg, reference_lists(ds), budget)
