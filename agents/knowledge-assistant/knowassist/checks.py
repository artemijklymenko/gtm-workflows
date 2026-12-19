"""Checks run on every answer before anything is shown.

Protects against: an uncited sentence, a citation to a passage that was not retrieved, a quote that is not in the
cited passage (dropped and counted), a number that is not in the cited passage, a superseded passage cited as if it
were current, a pricing answer without the standard discount line, instruction-like text in the answer.
Does not protect against: a sentence that is grounded and cited and still answers the wrong question.
"""
import re

from agentkit.guard import grounded, scan_output

from .index import CITE_RE

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers(text):
    return {n.replace(",", "").rstrip(".") for n in NUM_RE.findall(str(text))}


def has_history_marker(text, markers):
    low = str(text).lower()
    return any(re.search(rf"\b{re.escape(m)}\b", low) for m in markers)


CHECKS = ("citation_format", "retrieved", "quote", "number", "superseded", "pricing_line", "instruction_scan")


def check_answer(data, retrieved_ids, by_id, pricing, cfg, disable=()):
    """Return {ok, kept, dropped, problems}. `data` already matches the schema.

    A sentence whose quote is not in its cited passage is dropped. Any other failure is a problem and the whole
    answer is withheld. `disable` names checks to switch off, used only by the ablation report.
    """
    on = lambda name: name not in disable          # noqa: E731
    problems, kept, dropped = [], [], 0
    if data["status"] == "not_in_documents":
        if data["sentences"]:
            problems.append("a refusal must not carry sentences")
        return {"ok": not problems, "kept": [], "dropped": 0, "problems": problems}
    if not data["sentences"]:
        problems.append("an answer with no sentences")
    if not str(data.get("applies_to", "")).strip():
        problems.append("the answer does not say which tier or version it applies to")
    for i, s in enumerate(data["sentences"], start=1):
        cite = str(s.get("cite", "")).strip()
        if on("citation_format") and (not cite or not CITE_RE.match(cite)):
            problems.append(f"sentence {i} has no valid citation")
            continue
        if on("retrieved") and cite not in retrieved_ids or cite not in by_id:
            problems.append(f"sentence {i} cites {cite}, which was not retrieved")
            continue
        passage = by_id[cite]
        if on("quote") and not grounded(s.get("quote", ""), passage["text"]) and not grounded(s.get("quote", ""), passage["heading"]):
            dropped += 1
            continue
        missing = sorted(numbers(s["text"]) - numbers(passage["text"] + " " + passage["heading"]))
        if on("number") and missing:
            problems.append(f"sentence {i} has number {', '.join(missing)} that is not in {cite}")
            continue
        if on("superseded") and passage["status"] == "superseded" and not has_history_marker(s["text"], cfg["checks"]["history_markers"]):
            problems.append(f"sentence {i} cites superseded {cite} without saying it is an earlier version")
            continue
        kept.append(s)
    if on("instruction_scan") and scan_output([s["text"] for s in data["sentences"]] + [data.get("applies_to", ""), data.get("note", "")]):
        problems.append("the answer contains instruction-like text")
    if not kept and not problems:
        problems.append("no grounded sentence is left")
    if on("pricing_line") and pricing and not problems:
        line = cfg["pricing"]["standard_line"].lower()
        pin = cfg["retrieval"]["discount_policy_passage"]
        if not any(line in s["text"].lower() and s["cite"] == pin for s in kept):
            problems.append("a pricing answer must end with the standard discount line")
    return {"ok": not problems, "kept": kept if not problems else [], "dropped": dropped, "problems": problems}
