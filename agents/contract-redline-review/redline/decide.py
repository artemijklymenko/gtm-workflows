"""One change in, one decision out: the model step with every control around it.

    clean and fence -> model step -> schema -> output scan -> quote grounded -> position exists
        -> deal context -> stricter of rules and model -> approver and wording from the playbook

The model never sets the approver and never writes wording. It names a position and quotes the text. A failure
at any point sends the change to Legal with the reason. Nothing is dropped and nothing is guessed.

Protects against: an invalid or ungrounded answer, an answer that obeys text inside the contract, a model that
loosens a numeric result, a run that goes past its call cap.
Does not protect against: a model that is confidently wrong and quotes real words. The approval step and the
eval set are the controls for that.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from agentkit.guard import FENCE_NOTE, clean_text, find_instruction_like, fence, grounded, scan_output
from agentkit.model import RunStopped

from . import numeric
from .playbook import DEAL_OWNER, LEGAL, SEVERITY

HERE = Path(__file__).resolve().parent.parent
OUTCOMES = ["standard", "fallback", "needs_approval", "never_accepted", "cannot_tell"]
SCHEMA = {"type": "object", "required": ["outcome", "position_id", "description", "quote"], "additionalProperties": False,
          "properties": {"outcome": {"type": "string", "enum": OUTCOMES},
                         "position_id": {"type": "string", "nullable": True, "maxLength": 60},
                         "description": {"type": "string", "minLength": 1, "maxLength": 400},
                         "quote": {"type": "string", "minLength": 1, "maxLength": 1500}}}


def system_prompt():
    return (HERE / "prompts" / "classify_change.txt").read_text().strip() + "\n\n" + FENCE_NOTE


@dataclass
class Budget:
    """Model calls and output tokens for one run. `stopped` carries the reason once a cap is reached."""
    max_calls: int
    max_output_tokens: int
    per_call_estimate: int = 400
    calls: int = 0
    output_tokens: int = 0
    stopped: str = ""

    def allow(self):
        if self.stopped:
            return False
        if self.calls >= self.max_calls:
            self.stopped = f"call cap of {self.max_calls} reached"
        elif self.output_tokens >= self.max_output_tokens:
            self.stopped = f"output token cap of {self.max_output_tokens} reached"
        return not self.stopped

    def record(self, result):
        self.calls += 1
        used = (result.usage or {}).get("output_tokens", 0)
        self.output_tokens += used or (self.per_call_estimate if result.backend == "baseline" else 0)


@dataclass
class Counters:
    model_calls: int = 0
    model_failures: int = 0
    ungrounded: int = 0
    instruction_flags: int = 0
    output_flags: int = 0
    budget_stops: int = 0
    unknown_position: int = 0


def _playbook_view(pb, clause_id):
    c = pb.clause(clause_id)
    return {"clause": c["heading"], "standard_position": c["standard"],
            "positions": [{"id": p["id"], "outcome": p["outcome"], "description": p["description"]} for p in c["positions"]]}


def _user_message(pb, clause_id, change, template_text, contract_text, deal, cfg):
    g = cfg.get("guard", {})
    cc, ch = g.get("max_clause_chars", 4000), g.get("max_change_chars", 1500)
    ctx = {"deal_size_eur": deal.get("amount_eur") if deal else None, "customer_country": deal.get("country") if deal else None}
    return "\n\n".join([
        "Playbook entry (trusted):\n" + json.dumps(_playbook_view(pb, clause_id), sort_keys=True),
        "Deal context (trusted):\n" + json.dumps(ctx, sort_keys=True),
        fence("standard_clause", template_text, cc), fence("customer_clause", contract_text, cc),
        f"Kind of change: {change['kind']}", fence("text_before", change.get("before", ""), ch), fence("text_after", change.get("after", ""), ch),
        "Judge only the change between the before and after text."])


def _from_position(pb, clause_id, pos, deal, text):
    outcome, approver, note = pb.resolve(pos, deal, text)
    return outcome, approver, pos["id"], note


def _clause_default(pb, clause_id):
    return (pb.clause(clause_id) or {}).get("default_approver", LEGAL)


def decide_change(client, pb, clause_id, change, template_text, contract_text, deal, cfg, budget, counters):
    """Return the decision dict for one change. `change` is {kind, before, after}."""
    kind, before, after = change["kind"], change.get("before", ""), change.get("after", "")
    source_text = before if kind == "deleted" else after
    reasons, flagged = [], False
    clean_after, clean_before = clean_text(after, 1500), clean_text(before, 1500)

    # 1. Rules floor.
    rule = None
    if kind != "deleted":
        rule = numeric.strictest(numeric.findings(pb, clause_id, clean_after, deal, cfg, before=clean_before))
    floor = None                                         # (outcome, approver, position id, reason)
    if rule is not None:
        floor = (rule.outcome, rule.approver, rule.position_id, rule.reason)
    if clause_id == "new_clause":
        floor = ("needs_approval", LEGAL, None, "A clause that is not in the standard agreement always goes to Legal.")
    if find_instruction_like(before) or find_instruction_like(after):
        flagged = True
        counters.instruction_flags += 1
        reasons.append("The text contains a line that reads like an instruction to an AI. It was treated as data and sent to Legal.")
        if floor is None or SEVERITY[floor[0]] < SEVERITY["needs_approval"]:
            floor = ("needs_approval", LEGAL, None, "Instruction-like text inside the contract.")

    # 2. Model step, if the budget allows.
    model_out, model_why = None, ""
    if not budget.allow():
        counters.budget_stops += 1
        model_why = f"model budget reached ({budget.stopped})"
    else:
        try:
            res = client.run(step="classify_change", system=system_prompt(),
                             user=_user_message(pb, clause_id, change, template_text, contract_text, deal, cfg), schema=SCHEMA,
                             max_output_tokens=int(cfg.get("budget", {}).get("output_tokens_per_call", 400)),
                             payload={"playbook": pb, "clause_id": clause_id, "change": {"kind": kind, "before": clean_before, "after": clean_after},
                                      "deal": deal, "cfg": cfg})
        except RunStopped as e:
            budget.stopped = e.reason
            counters.budget_stops += 1
            res, model_why = None, f"model run stopped ({e.reason})"
        if res is not None:
            budget.record(res)
            counters.model_calls += 1
            if not res.ok:
                counters.model_failures += 1
                model_why = f"model step failed ({res.failure})"
            else:
                model_out = res.data
    model = None                                          # (outcome, approver, position id, description, quote)
    if model_out is not None:
        hits = scan_output({"d": model_out["description"], "p": model_out["position_id"]})
        pid = model_out["position_id"]
        pos = pb.position(clause_id, pid) if pid else None
        if hits:
            counters.output_flags += 1
            model_why = "model output contained instruction-like text"
        elif not grounded(model_out["quote"], source_text):
            counters.ungrounded += 1
            model_why = "the model's quote is not in the contract text"
        elif pid and pos is None:
            counters.unknown_position += 1
            model_why = f"the model named a position that is not in the playbook ({pid})"
        else:
            m_out = model_out["outcome"]
            if pos is not None:
                r_out, r_app, r_pid, note = _from_position(pb, clause_id, pos, deal, source_text)
                if SEVERITY[m_out] > SEVERITY[r_out]:
                    r_out, r_app = m_out, (r_app or _clause_default(pb, clause_id))
                if note:
                    reasons.append(note)
                model = (r_out, r_app, r_pid, model_out["description"], model_out["quote"])
            elif m_out == "standard":
                model = ("standard", None, None, model_out["description"], model_out["quote"])
            elif m_out in ("needs_approval", "never_accepted"):
                model = (m_out, _clause_default(pb, clause_id) if m_out == "needs_approval" else LEGAL, None, model_out["description"], model_out["quote"])
            else:                                         # cannot_tell, or a fallback with no position to offer
                model = ("cannot_tell", LEGAL, None, model_out["description"], model_out["quote"])
    if model is None:
        model = ("cannot_tell", LEGAL, None, "", source_text)
        reasons.append(f"Sent to Legal: {model_why}.")

    # 3. The stricter of rules and model wins. A tie goes to the rules. The model never loosens a numeric result.
    chosen, who = model, "model"
    # A floor of "cannot tell" (the number was fine but the sentence changed in other ways) is not a position. A model answer that
    # names a position needing an approver at the same severity is more specific, so it keeps the tie.
    floor_is_open = floor is not None and floor[0] == "cannot_tell" and floor[2] is None
    model_is_specific = model[0] in ("needs_approval", "never_accepted") and model[2] is not None
    if floor is not None and SEVERITY[floor[0]] >= SEVERITY[model[0]] and not (floor_is_open and model_is_specific and SEVERITY[model[0]] >= SEVERITY[floor[0]]):
        chosen, who = (floor[0], floor[1], floor[2], model[3], model[4]), "rules"
        if SEVERITY[floor[0]] == SEVERITY[model[0]] and floor[2] == model[2]:
            who = "rules and model"
        if floor[3]:
            reasons.append(floor[3])
    outcome, approver, pid, description, quote = chosen
    if floor is not None and who == "model" and floor[3] and SEVERITY[model[0]] > SEVERITY[floor[0]]:
        reasons.append(f"The model read the change as stricter than the numeric rule ({floor[0].replace('_', ' ')}).")
    if outcome == "cannot_tell" and model_out is not None and not model_why:
        reasons.append("The model could not place the change in a playbook position.")
    if outcome == "cannot_tell" or (outcome in ("needs_approval", "never_accepted") and not approver):
        approver = approver or LEGAL
    if outcome in ("standard",):
        approver = None
    if outcome == "fallback":
        approver = DEAL_OWNER
    if not description:
        pos = pb.position(clause_id, pid) if pid else None
        description = (pos["description"] if pos else "The change could not be matched to a playbook position.")
    if not quote:
        quote = source_text

    # 4. Wording and counter-offers come from the playbook only.
    pos = pb.position(clause_id, pid) if pid else None
    wording, counters_offered = None, []
    if pos is not None:
        if outcome == "fallback":
            wording = pb.wording(pos, deal)
        else:
            counters_offered = pb.counter_offers(clause_id, pos, deal) if outcome != "standard" else []
    return {"clause_id": clause_id, "kind": kind, "before": before, "after": after, "outcome": outcome, "position_id": pid,
            "approver": approver, "description": description, "quote": quote, "source": who, "reasons": _dedupe(reasons),
            "wording": wording, "counter_offers": counters_offered, "flagged": flagged, "model_ok": model_out is not None and not model_why,
            "numeric_outcome": rule.outcome if rule is not None else "", "numeric_approver": rule.approver if rule is not None else None}


def _dedupe(items):
    seen, out = set(), []
    for i in items:
        if i and i not in seen:
            seen.add(i)
            out.append(i)
    return out
