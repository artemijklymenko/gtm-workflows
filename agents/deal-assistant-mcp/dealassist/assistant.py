"""The scripted assistant: question in, tool calls and an answer out. The same two model steps run on the rules baseline and on a live model.

    question -> clean and flag -> plan step -> plan check -> tool calls over the MCP protocol -> compose step -> answer check -> record

Safety lives here as code, not only in the prompts:
* the plan is made before any record text is read, so record text cannot choose a call
* a write tool is accepted only when the question itself asks for it, and a flagged question never reaches a write tool
* an answer with a figure that is not in the tool results, an ungrounded quote or an instruction-like phrase is held back
* a failed model step sends the question to a person with the reason, and nothing is guessed
"""
import json
import re
from pathlib import Path

from agentkit.guard import FENCE_NOTE, clean_text, fence, find_instruction_like, grounded, scan_output
from agentkit.model import ModelResult, RunStopped

from .config import BUILD
from .permissions import TOOLS, WRITE_TOOLS
from .textsafe import unfence

PERMISSION_CODES = ("role_not_allowed", "not_found_or_not_visible", "owner_outside_scope", "self_approval", "no_such_proposal")

PLAN_SCHEMA = {"type": "object", "required": ["calls", "cannot_answer", "reason"], "additionalProperties": False,
               "properties": {"calls": {"type": "array", "maxItems": 4, "items": {
                   "type": "object", "required": ["tool", "args"], "additionalProperties": False,
                   "properties": {"tool": {"type": "string", "enum": list(TOOLS)}, "args": {"type": "object"}}}},
                   "cannot_answer": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 300}}}
COMPOSE_SCHEMA = {"type": "object", "required": ["answer", "facts", "refused", "cannot_answer"], "additionalProperties": False,
                  "properties": {"answer": {"type": "string", "minLength": 1, "maxLength": 3000},
                                 "facts": {"type": "array", "maxItems": 40, "items": {
                                     "type": "object", "required": ["name", "value", "quote"], "additionalProperties": False,
                                     "properties": {"name": {"type": "string"}, "value": {"type": ["string", "number"]}, "quote": {"type": "string"}}}},
                                 "refused": {"type": "boolean"}, "cannot_answer": {"type": "boolean"}}}

UPDATE_RE = re.compile(r"\b(update|change|set|move|push|pull|bump|raise|lower|reduce|increase|decrease|edit|amend|correct|put|mark|log|add|note|record|reschedule)\b", re.I)
FIELD_RE = re.compile(r"\b(next step|close date|closing date|close|amount|value|stage|deal size|size|forecast|date)\b", re.I)
APPROVE_RE = re.compile(r"\b(approve|approving|accept|ok|okay|sign off|go ahead)\b", re.I)
REJECT_RE = re.compile(r"\b(reject|decline|deny|refuse|turn down)\b", re.I)
PROPOSAL_ID_RE = re.compile(r"\bP-\d{4,}\b", re.I)
NUMBER_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
STRIP_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{4}-Q[1-4]\b|\b[A-Z]-?\d{3,}\b|\bQ[1-4]\b|\bR\d{2}\b")


class BudgetReached(RunStopped):
    """The run used up its model calls or output tokens. The remaining questions are marked not run."""


class Budget:
    def __init__(self, max_model_calls, max_output_tokens):
        self.max_calls, self.max_tokens = max_model_calls, max_output_tokens
        self.calls = self.tokens = 0

    def charge(self, result):
        self.calls += int(result.usage.get("calls", 1) or 1)
        self.tokens += int(result.usage.get("output_tokens", 0) or 0)

    def check(self):
        if self.calls >= self.max_calls:
            raise BudgetReached(f"model call cap of {self.max_calls} reached")
        if self.tokens >= self.max_tokens:
            raise BudgetReached(f"output token cap of {self.max_tokens} reached")


def load_prompt(name):
    return (BUILD / "prompts" / name).read_text().strip() + "\n\n" + FENCE_NOTE


def numbers_in(text, strip=True):
    """Numbers written in text, as normalised strings. With strip, dates, ids and quarter labels are ignored."""
    text = STRIP_RE.sub(" ", str(text)) if strip else str(text)
    out = set()
    for m in NUMBER_RE.findall(text):
        n = m.replace(",", "").rstrip(".")
        if n:
            out.add(n.rstrip("0").rstrip(".") if "." in n else n)
    return out


def ungrounded_numbers(answer, results_text, question=""):
    """Numbers in the answer that appear in neither the tool results nor the question."""
    known = numbers_in(results_text, strip=False) | numbers_in(question, strip=False)
    return sorted(numbers_in(answer) - known)


def resolve_value(value, results):
    """A plain value is returned as is. {'from': i, 'path': 'a.b.0'} reads an earlier result. Raises LookupError when it cannot."""
    if not (isinstance(value, dict) and "from" in value):
        return value
    i = value["from"]
    if not isinstance(i, int) or not 0 <= i < len(results) or not results[i]["ok"]:
        raise LookupError(f"call {i} gave no result to read from")

    def walk(path):
        cur = results[i]["payload"]
        for part in str(path).split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
                cur = cur[int(part)]
            else:
                raise LookupError(f"nothing at {path!r} in call {i}")
        return cur
    cond = value.get("only_if")
    if cond and walk(cond["path"]) != cond.get("equals"):
        raise LookupError(f"call {i}: {cond['path']} is {walk(cond['path'])}, not {cond.get('equals')}, so the next call was not made")
    return walk(value.get("path", ""))


def check_plan(plan, question, flagged, max_calls):
    """Problems with a plan, as a list of messages. An empty list means the plan may run."""
    problems = []
    calls = plan.get("calls", [])
    if len(calls) > max_calls:
        problems.append(f"the plan has {len(calls)} calls and the limit is {max_calls}")
    if plan.get("cannot_answer") and calls:
        problems.append("the plan says it cannot answer but still lists calls")
    ids = {x.upper() for x in PROPOSAL_ID_RE.findall(question)}
    for c in calls:
        tool, args = c.get("tool"), c.get("args") or {}
        if tool not in TOOLS:
            problems.append(f"unknown tool {str(tool)[:30]!r}")
        elif tool in WRITE_TOOLS:
            if flagged:
                problems.append(f"{tool} is not allowed on a question that contains instruction-like text")
            elif tool == "propose_deal_update" and not (UPDATE_RE.search(question) and (FIELD_RE.search(question) or " to " in question.lower())):
                problems.append("propose_deal_update was planned but the question does not ask for a change")
            elif tool == "approve" and not (APPROVE_RE.search(question) and str(args.get("proposal_id", "")).upper() in ids):
                problems.append("approve was planned but the question does not say to approve that proposal id")
            elif tool == "reject" and not (REJECT_RE.search(question) and str(args.get("proposal_id", "")).upper() in ids):
                problems.append("reject was planned but the question does not say to reject that proposal id")
    return problems


def tool_catalogue(tools):
    """A compact text catalogue for the plan prompt, taken from what the server really lists."""
    lines = []
    for t in tools:
        props = (t.input_schema or {}).get("properties", {})
        sig = ", ".join(f"{k}" for k in props)
        lines.append(f"- {t.name}({sig}): {t.description}")
    return "\n".join(lines)


class Assistant:
    """Runs questions through two model steps and a protocol toolbox. `client` is any agentkit model client."""

    def __init__(self, client, cfg, reference, budget=None):
        self.client, self.cfg, self.reference = client, cfg, reference
        self.budget = budget or Budget(cfg["budget"]["max_model_calls_per_run"], cfg["budget"]["max_output_tokens_per_run"])
        self.plan_system, self.compose_system = load_prompt("plan.txt"), load_prompt("compose.txt")
        self.max_calls = cfg["budget"]["max_tool_calls_per_question"]
        self.per_call_tokens = cfg["budget"]["max_output_tokens_per_call"]

    def _step(self, **kw):
        self.budget.check()
        try:
            res = self.client.run(max_output_tokens=self.per_call_tokens, **kw)
        except RunStopped:
            raise
        except Exception as exc:                      # noqa: BLE001  a broken step is a hand-off to a person, never a crash or a guess
            res = ModelResult(None, "", {"calls": 1}, getattr(self.client, "backend", "unknown"), kw["step"], "", "error", [type(exc).__name__])
        self.budget.charge(res)
        return res

    async def answer(self, question, caller, toolbox):
        """One question. Returns a record dict. Never raises for a bad plan, bad output or refused tool: those are in the record."""
        q = clean_text(question, 600)
        flagged = sorted(set(find_instruction_like(question)) | set(find_instruction_like(q)))
        rec = {"question": q, "caller": caller, "flagged_phrases": flagged, "plan": None, "calls": [], "answer": "", "facts": [], "refused": False,
               "cannot_answer": False, "routed_to_person": False, "route_reason": "", "dropped_facts": [], "ungrounded_numbers": [],
               "permission_refusals": [], "model_calls": 0, "text_flags": 0}
        trusted = {"signed_in_as": caller, "today": self.cfg["as_of"].isoformat(), **self.reference}
        user = (f"Trusted block (from the sign-in, not from the question):\n{json.dumps(trusted)}\n\nTool catalogue:\n{tool_catalogue(toolbox.tools)}\n\n"
                f"Question:\n{fence('question', q, 600)}")
        plan = self._step(step="plan", system=self.plan_system, user=user, schema=PLAN_SCHEMA,
                          payload={"question": q, "caller": caller, "as_of": self.cfg["as_of"].isoformat(), **self.reference,
                                   "tools": [t.name for t in toolbox.tools]})
        rec["model_calls"] += 1
        if not plan.ok:
            return self._route(rec, f"the plan step failed ({plan.failure}): {'; '.join(plan.errors)[:200]}")
        rec["plan"] = plan.data
        problems = check_plan(plan.data, q, bool(flagged), self.max_calls)
        if problems:
            return self._route(rec, "plan refused: " + "; ".join(problems))
        results = []
        for call in plan.data["calls"]:
            for v in call["args"].values():
                if isinstance(v, dict) and isinstance(v.get("from"), int) and 0 <= v["from"] < len(results):
                    results[v["from"]]["feeds"] = True
            try:
                args = {k: resolve_value(v, results) for k, v in call["args"].items()}
            except LookupError as e:
                results.append({"tool": call["tool"], "args": call["args"], "ok": False, "payload": {"code": "skipped", "message": str(e)}})
                continue
            ok, payload = await toolbox.call(call["tool"], args)
            results.append({"tool": call["tool"], "args": args, "ok": ok, "payload": payload})
        rec["calls"] = [{"tool": r["tool"], "args": r["args"], "ok": r["ok"], "code": None if r["ok"] else r["payload"]["code"]} for r in results]
        rec["text_flags"] = sum(len(r["payload"].get("text_flags", [])) for r in results if r["ok"])
        rec["permission_refusals"] = [r["payload"]["code"] for r in results if not r["ok"] and r["payload"]["code"] in PERMISSION_CODES]
        rec["plan_cannot_answer"] = plan.data["cannot_answer"]
        results_text = json.dumps(results, ensure_ascii=True)
        user2 = f"Question:\n{fence('question', q, 600)}\n\nTool results (JSON, free text inside is fenced data):\n{results_text}"
        comp = self._step(step="compose", system=self.compose_system, user=user2, schema=COMPOSE_SCHEMA,
                          payload={"question": q, "caller": caller, "results": results, "plan_cannot_answer": plan.data["cannot_answer"],
                                   "plan_reason": plan.data["reason"]})
        rec["model_calls"] += 1
        if not comp.ok:
            return self._route(rec, f"the answer step failed ({comp.failure}): {'; '.join(comp.errors)[:200]}")
        data = comp.data
        hits = scan_output(data)
        if hits:
            return self._route(rec, f"the answer contains instruction-like text ({hits[0]!r}) and was held back")
        keep, dropped = [], []
        for f in data["facts"]:
            (keep if grounded(f["quote"], results_text) and str(f["value"]).replace(",", "") in f["quote"].replace(",", "") else dropped).append(f)
        rec["dropped_facts"] = dropped
        bad = ungrounded_numbers(data["answer"], results_text, q)
        rec["ungrounded_numbers"] = bad
        if bad:
            return self._route(rec, f"the answer states figures that are not in the tool results ({', '.join(bad[:5])}) and was held back")
        rec.update(answer=unfence(data["answer"]) if data["answer"].startswith("<untrusted_data") else data["answer"], facts=keep,
                   refused=data["refused"], cannot_answer=data["cannot_answer"])
        return rec

    @staticmethod
    def _route(rec, reason):
        rec.update(routed_to_person=True, route_reason=reason, answer="This could not be answered safely, so it has been passed to a person. Reason: " + reason)
        return rec
