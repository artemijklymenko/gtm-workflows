"""The review pipeline: returned contracts in, review pages, escalation rows and proposals out.

It reads only `inputs/`, `playbook.yaml`, `config.yaml` and the shared deal data. It never reads the answer key or the eval set.

Protects against: an unreadable, empty, duplicate or unknown contract (quarantined with a reason), a model that
fails or runs out of budget (the change goes to Legal with the reason), a contract that talks to the model.
Does not protect against: a contract that is a different document in the same format. It would show many changes.
"""
import json
import re
from collections import Counter
from pathlib import Path

import yaml

from agentkit.guard import clean_text, find_instruction_like
from agentkit.model import BaselineClient

from .align import align_clauses
from .baseline import baseline_classify
from .context import load_deal_table
from .decide import Budget, Counters, decide_change
from .diff import detect_renames, diff_clause
from .parse import ParseError, parse_agreement
from .playbook import LEGAL, PlaybookError, load_playbook
from .review import write_outputs
from .text import split_sentences

DEAL_ID = re.compile(r"D\d{5}")
MAX_FILE_CHARS = 300_000


class InputError(Exception):
    """A required input is missing. The message says which."""


def load_config(build_dir):
    return yaml.safe_load((Path(build_dir) / "config.yaml").read_text())


def default_client():
    return BaselineClient({"classify_change": baseline_classify})


def _clause_deleted_decision(pb, tclause, cid):
    text = tclause.text
    return {"clause_id": cid, "kind": "clause_deleted", "before": text, "after": "", "outcome": "needs_approval", "position_id": None, "approver": LEGAL,
            "description": f"The whole clause \"{tclause.heading}\" is missing from the returned contract, with no comment.", "quote": text[:80],
            "source": "rules", "reasons": ["A deleted clause always goes to Legal."], "wording": None, "counter_offers": [], "flagged": False, "model_ok": False}


def _no_playbook_decision(tclause, change):
    return {"clause_id": "", "kind": change["kind"], "before": change.get("before", ""), "after": change.get("after", ""), "outcome": "cannot_tell",
            "position_id": None, "approver": LEGAL, "description": "The playbook has no entry for this clause.", "quote": change.get("after") or change.get("before", ""),
            "source": "rules", "reasons": ["No playbook entry for this clause. Sent to Legal."], "wording": None, "counter_offers": [], "flagged": False, "model_ok": False}


def _map_rename(clauses, rename):
    """Write the template's defined term back over the contract's. Returns the number of sentences changed."""
    n = 0
    for c in clauses:
        new_lines = []
        for line in c.lines:
            out = line
            for new, old in rename.items():
                out = re.sub(rf"\b{re.escape(new)}\b", old, out)
            n += len(split_sentences(line)) if out != line else 0
            new_lines.append(out)
        c.lines = new_lines
    return n


_CLAUSE_REF = re.compile(r"\b(clause|section|article)(\s+)(\d{1,2})((?:\.\d+)*)", re.I)


def _map_refs(clauses, number_map):
    """Write the template's clause numbers over the contract's references, where the contract renumbered its clauses.

    A reference to a number that no aligned clause carries is left alone, so it shows as a change."""
    for c in clauses:
        c.lines = [_CLAUSE_REF.sub(lambda m: f"{m.group(1)}{m.group(2)}{number_map.get(m.group(3), m.group(3))}{m.group(4)}", line) for line in c.lines]


def review_contract(pb, template, text, deal, client, cfg, budget, counters):
    """Review one contract text. Raises ParseError when the text cannot be read as an agreement."""
    ag = parse_agreement(text)
    al = align_clauses(template.clauses, ag.clauses, cfg.get("alignment"))
    rename = detect_renames([(template.clauses[ti].sentences, ag.clauses[ci].sentences) for ti, ci, _ in al.pairs],
                            cfg.get("cosmetic", {}).get("rename_min_support", 3))
    _map_refs(ag.clauses, {str(ag.clauses[ci].number): str(template.clauses[ti].number) for ti, ci, _ in al.pairs})
    cosmetic = Counter()
    if rename:
        _map_rename(ag.clauses, rename)
        cosmetic["defined term rename"] += 1
    if al.renumbered:
        cosmetic["renumbering"] += 1
    if al.moved:
        cosmetic["moved clause"] += al.moved
    flags = []
    for s in split_sentences(ag.preamble) + [s for c in ag.clauses for s in c.sentences]:
        if find_instruction_like(s):
            flags.append(clean_text(s, 300))
    ordered = []                                              # (sort key, decision)
    typo = cfg.get("cosmetic", {}).get("typo_min_ratio", 0.8)
    for ti, ci, _ in al.pairs:
        t, c = template.clauses[ti], ag.clauses[ci]
        cid = pb.clause_for_heading(t.heading)
        d = diff_clause(t, c, None, typo, cid or "")
        cosmetic.update({k.replace("_", " "): v for k, v in d.cosmetic.items()})
        for k, ch in enumerate(d.changes):
            change = {"kind": ch.kind, "before": ch.before, "after": ch.after}
            dec = _no_playbook_decision(t, change) if cid is None else decide_change(client, pb, cid, change, t.text, c.text, deal, cfg, budget, counters)
            dec["clause_heading"] = t.heading
            ordered.append(((ti, k), dec))
    for ti in al.deleted:
        t = template.clauses[ti]
        cid = pb.clause_for_heading(t.heading) or ""
        dec = _clause_deleted_decision(pb, t, cid)
        dec["clause_heading"] = t.heading
        ordered.append(((ti, 0), dec))
    for k, ci in enumerate(al.added):
        c = ag.clauses[ci]
        change = {"kind": "added", "before": "", "after": f"{c.heading}. {c.text}"}
        dec = decide_change(client, pb, "new_clause", change, "", c.text, deal, cfg, budget, counters)
        dec["clause_heading"] = f"{c.heading.title() if c.heading.isupper() else c.heading} (new clause)"
        ordered.append(((1000 + ci, 0), dec))
    ordered.sort(key=lambda x: x[0])
    changes = []
    for n, (_, dec) in enumerate(ordered, 1):
        dec["change_id"] = f"{deal['deal_id']}-C{n:02d}"
        changes.append(dec)
    return {"deal": deal, "changes": changes, "cosmetic": dict(sorted(cosmetic.items())), "flags": flags, "rename": next(iter(rename), "") if rename else "",
            "clauses_read": len(ag.clauses), "clauses_matched": len(al.pairs), "clauses_added": len(al.added), "clauses_deleted": len(al.deleted)}


def read_contracts(contracts_dir, deals):
    """Yield (deal id, text or None, quarantine reason). Sorted by file name. The first file for a deal wins."""
    d = Path(contracts_dir)
    if not d.is_dir():
        raise InputError(f"contracts folder not found: {d}")
    seen = set()
    for p in sorted(d.glob("*.md")):
        deal_id = p.stem
        if not DEAL_ID.fullmatch(deal_id):
            yield p.name, "", None, "the file name is not a deal id"
            continue
        if deal_id in seen:
            yield p.name, deal_id, None, "a second file for the same deal. The first file by name is used"
            continue
        seen.add(deal_id)
        if deal_id not in deals:
            yield p.name, deal_id, None, "the deal id is not in the deal data"
            continue
        if deals[deal_id]["outcome"] != "open":
            yield p.name, deal_id, None, "the deal is not open"
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            yield p.name, deal_id, None, "the file is not readable text"
            continue
        if not text.strip():
            yield p.name, deal_id, None, "the file is empty"
        elif len(text) > MAX_FILE_CHARS:
            yield p.name, deal_id, None, f"the file is longer than {MAX_FILE_CHARS:,} characters"
        else:
            yield p.name, deal_id, text, ""


def run_pipeline(build_dir, root, client=None, out_dir=None, contracts_dir=None, cfg=None, write=True):
    """Review every contract. Returns {"reviews", "quarantine", "counters", "budget", ...}. Writes pages and CSVs unless write=False."""
    build = Path(build_dir)
    cfg = cfg or load_config(build)
    out_dir = Path(out_dir) if out_dir else build / "out"
    pb = load_playbook(build / "playbook.yaml")
    tpath = build / "inputs" / "template" / "standard_agreement.md"
    if not tpath.is_file():
        raise InputError(f"template not found: {tpath}")
    try:
        template = parse_agreement(tpath.read_text())
    except ParseError as e:
        raise InputError(f"the template cannot be read: {e}")
    deals = load_deal_table(root)
    client = client or default_client()
    b = cfg["budget"]
    budget = Budget(b["max_calls_per_run"], b["max_output_tokens_per_run"], b.get("output_tokens_per_call", 400))
    counters = Counters()
    reviews, quarantine = [], []
    for name, deal_id, text, reason in read_contracts(contracts_dir or build / "inputs" / "contracts", deals):
        if text is None:
            quarantine.append({"file": name, "deal_id": deal_id, "reason": reason})
            continue
        try:
            reviews.append(review_contract(pb, template, text, deals[deal_id], client, cfg, budget, counters))
        except ParseError as e:
            quarantine.append({"file": name, "deal_id": deal_id, "reason": f"the contract cannot be read: {e}"})
    if write:
        write_outputs(out_dir, reviews, quarantine)
    return {"reviews": reviews, "quarantine": quarantine, "counters": counters, "budget": budget, "playbook": pb, "out_dir": out_dir, "template": template}


def summarise(result):
    """Plain counts for the run summary file."""
    reviews = result["reviews"]
    changes = [c for r in reviews for c in r["changes"]]
    cos = Counter()
    for r in reviews:
        cos.update(r["cosmetic"])
    c = result["counters"]
    return {"contracts_reviewed": len(reviews), "contracts_quarantined": len(result["quarantine"]), "changes": len(changes),
            "by_outcome": dict(sorted(Counter(x["outcome"] for x in changes).items())),
            "by_approver": dict(sorted(Counter(x["approver"] or "none" for x in changes).items())),
            "cosmetic_edits_set_aside": sum(cos.values()), "cosmetic_by_kind": dict(sorted(cos.items())),
            "contracts_with_instruction_like_text": sum(1 for r in reviews if r["flags"]),
            "model_calls": c.model_calls, "model_failures": c.model_failures, "ungrounded_quotes": c.ungrounded,
            "budget_stops": c.budget_stops, "output_tokens_estimated": result["budget"].output_tokens,
            "changes_with_a_numeric_rule": sum(1 for x in changes if x.get("numeric_outcome")),
            "changes_settled_by_numeric_rule_alone": sum(1 for x in changes if x.get("numeric_outcome") and x["outcome"] == x["numeric_outcome"]
                                                         and x["approver"] == x.get("numeric_approver"))}
