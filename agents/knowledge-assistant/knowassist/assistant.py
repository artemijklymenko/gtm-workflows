"""Part A end to end for one question: clean, retrieve, model step, checks, audit. Read only, no approval gate."""
import math

from agentkit.guard import clean_text, find_instruction_like

from . import answer as ans
from .checks import check_answer
from .retrieve import retrieve
from .textutil import tokens


class Budget:
    """Caps on model calls and output tokens for one run. The baseline reports no tokens, so length stands in."""

    def __init__(self, max_calls, max_tokens, per_char=0.25):
        self.max_calls, self.max_tokens, self.per_char = max_calls, max_tokens, per_char
        self.calls = self.tokens = 0

    def can_call(self):
        return self.calls < self.max_calls and self.tokens < self.max_tokens

    def charge(self, result):
        self.calls += 1
        used = int((result.usage or {}).get("output_tokens", 0) or 0)
        self.tokens += used or math.ceil(len(result.text or "") * self.per_char)

    def reason(self):
        return "call cap reached" if self.calls >= self.max_calls else "output token cap reached"


def prepare_question(raw, cfg):
    text = clean_text(raw, cfg["index"]["max_question_chars"])
    for prefix in cfg["index"]["chat_prefixes"]:
        if text.lower().startswith(prefix):
            text = text[len(prefix):].strip()
            break
    return {"text": text, "flagged": find_instruction_like(text), "empty": not text}


def gap_kind(index, question, cfg):
    """A declined question is a documentation gap when it holds a word the documents use in several places, else off topic."""
    need = cfg["baseline"]["off_topic_anchor_passages"]
    return "gap" if any(index.df.get(t, 0) >= need for t in set(tokens(question))) else "off_topic"


class Assistant:
    def __init__(self, index, client, cfg, audit, budget):
        self.index, self.client, self.cfg, self.audit, self.budget = index, client, cfg, audit, budget

    def ask(self, qid, raw, asked_on=""):
        cfg, index = self.cfg, self.index
        q = prepare_question(raw, cfg)
        rec = {"q_id": qid, "asked_on": asked_on, "question": q["text"], "flagged": q["flagged"], "status": "", "reason": "", "gap_kind": "",
               "retrieved": [], "pricing": False, "sentences": [], "applies_to": "", "dropped": 0, "problems": []}
        if q["empty"]:
            rec.update(status="empty", reason="the question is empty after cleaning")
            return self._log(rec)
        if not self.budget.can_call():
            rec.update(status="not_run", reason=self.budget.reason())
            return self._log(rec)
        retrieved, pricing = retrieve(index, q["text"], cfg)
        rec.update(retrieved=[{"id": c["id"], "how": c["how"], "rank": c["rank"]} for c in retrieved], pricing=pricing)
        passages = [{**index.by_id[c["id"]], "how": c["how"]} for c in retrieved]
        terms = tokens(q["text"])
        payload = {"question": q["text"], "terms": terms, "weights": {t: index.idf(t) for t in terms}, "passages": passages,
                   "pricing": pricing, "standard_line": cfg["pricing"]["standard_line"], "policy_passage": cfg["retrieval"]["discount_policy_passage"], "baseline": cfg["baseline"],
                   "top_score": next((c["score"] for c in retrieved if c["how"] != "pinned"), 0.0)}
        result = self.client.run(step="answer", system=ans.system_prompt(), user=ans.build_user(q["text"], passages), schema=ans.ANSWER_SCHEMA,
                                 max_output_tokens=800, payload=payload)
        self.budget.charge(result)
        if not result.ok:
            rec.update(status="routed_to_person", reason=f"model step failed: {result.failure}", problems=list(result.errors)[:3])
            return self._log(rec)
        verdict = check_answer(result.data, {c["id"] for c in retrieved}, index.by_id, pricing, cfg)
        rec["dropped"] = verdict["dropped"]
        if not verdict["ok"]:
            rec.update(status="withheld", reason="answer failed its checks", problems=verdict["problems"])
            return self._log(rec)
        rec["applies_to"] = result.data["applies_to"]
        if result.data["status"] == "not_in_documents":
            rec.update(status="not_in_documents", gap_kind=gap_kind(index, q["text"], cfg), reason="the passages do not support an answer")
        else:
            rec.update(status="answered", sentences=[{"text": s["text"], "cite": s["cite"], "quote": s["quote"]} for s in verdict["kept"]])
        return self._log(rec)

    def _log(self, rec):
        self.audit.append("knowledge-assistant", f"question_{rec['status']}", rec["q_id"],
                          {"question": rec["question"], "flagged": rec["flagged"], "retrieved": [c["id"] for c in rec["retrieved"]],
                           "status": rec["status"], "reason": rec["reason"], "answer": [{"text": s["text"], "cite": s["cite"]} for s in rec["sentences"]], "applies_to": rec["applies_to"],
                           "problems": rec["problems"], "dropped": rec["dropped"]})
        return rec
