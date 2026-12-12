"""Build the 36 returned contracts, the template file and the answer key from the scenario catalogue.

Generator side only. The pipeline never imports this module.
"""
import csv
import random
import re
from pathlib import Path

from . import gen_scenarios as gs
from . import gen_template
from .context import load_deal_table

ANSWER_COLUMNS = ["deal_id", "planted_id", "scenario", "type", "clause_id", "kind", "expected_outcome", "expected_approver", "expected_position",
                  "quote", "deal_amount_eur", "deal_country", "note"]
COSMETIC_COLUMNS = ["deal_id", "edit", "clause_id", "detail"]
STYLES = ["hash", "bold", "plain", "caps"]
LINE_STYLES = ["numbered", "bullet", "plain"]
RENAMES = ["Client", "Subscriber"]
SPELLING_EDITS = [("intellectual_property", "licence", "license"), ("security", "organisational", "organizational"), ("notices", "email", "e-mail")]
NUMBER_EDITS = [("fees_payment", "within 30 days", "within thirty (30) days"), ("termination", "within 30 days of notice", "within thirty (30) days of notice"),
                ("subcontractors", "30 days' notice", "thirty (30) days' notice"), ("term_renewal", "at least 60 days before the end", "at least sixty (60) days before the end")]
TYPO_EDITS = [("confidentiality", "independently developed", "independantly developed"), ("security", "good industry practice", "good industrey practice"),
              ("publicity", "sales materials", "sales materails"), ("service_levels", "planned maintenance", "planned maintainance")]


def pick_deals(root, n, rng):
    deals = load_deal_table(root)
    pool = sorted((d for d in deals.values() if d["outcome"] == "open" and d["stage"] in ("Negotiation", "Proposal")), key=lambda d: (d["amount_eur"], d["deal_id"]))
    step = len(pool) / n
    picked = []
    for i in range(n):
        lo, hi = int(i * step), max(int(i * step), int((i + 1) * step) - 1)
        picked.append(pool[rng.randint(lo, hi)])
    return picked


WORKED = ("pay_forty-five (45) days", "cap_no_limit")      # the README's worked example: one fallback, one change for Legal


def allocate(deal_count, rng, worked_index):
    """Scenario ids per contract. Every scenario once, then a second round of single-change scenarios.

    Contract `worked_index` gets the two worked-example scenarios and nothing else."""
    cat = gs.catalogue()
    order = [s for s in cat if s.id not in WORKED]
    rng.shuffle(order)
    second = [s for s in cat if s.type in ("numeric", "words", "structural") and s.family not in ("new clause", "deleted clause")]
    rng.shuffle(second)
    buckets = [[] for _ in range(deal_count)]
    buckets[worked_index] = [s for s in cat if s.id in WORKED]

    def place(s):
        need = set(s.clauses)
        options = [i for i in range(deal_count) if i != worked_index and not need & {c for sc in buckets[i] for c in sc.clauses} and all(sc.id != s.id for sc in buckets[i])]
        if not options:
            return False
        i = min(options, key=lambda k: (len(buckets[k]), k))
        buckets[i].append(s)
        return True
    for s in order:
        place(s)
    for s in [x for x in second if x.id not in WORKED][:30]:
        place(s)
    return buckets


def _replace_everywhere(doc, old, new):
    for c in doc.clauses + doc.new_clauses:
        c["lines"] = [re.sub(rf"\b{old}\b", new, l) for l in c["lines"]]
        c["heading"] = c["heading"]
    for p in doc.planted:
        p["quote"] = re.sub(rf"\b{old}\b", new, p["quote"])


def add_noise(doc, scen_ids, rng, deal_id, only=None):
    """Cosmetic edits that must not raise an alarm. They avoid clauses that carry a planted change, except for the hidden-change case."""
    log = doc.cosmetic
    free = lambda cid: cid not in doc.busy                                            # noqa: E731
    if "hidden_cap_plus_indemnity_amounts" in scen_ids:                              # a real change inside a clause that is otherwise only reformatted
        c = doc.get("liability")
        c["lines"][1], c["lines"][2] = c["lines"][2], c["lines"][1]
        log.append({"deal_id": deal_id, "edit": "sentence_order", "clause_id": "liability", "detail": "two sentences swapped around the real change"})
    ops = ["spelling", "number_style", "typo", "move_clause", "rename", "reformat"]
    rng.shuffle(ops)
    chosen = list(only) if only else ops[:rng.randint(2, 4)]
    for op in chosen:
        if op == "spelling":
            cid, old, new = rng.choice(SPELLING_EDITS)
            if free(cid):
                doc.sub(cid, old, new)
                log.append({"deal_id": deal_id, "edit": "spelling", "clause_id": cid, "detail": f"{old} to {new}"})
        elif op == "number_style":
            cid, old, new = rng.choice(NUMBER_EDITS)
            if free(cid):
                doc.sub(cid, old, new)
                log.append({"deal_id": deal_id, "edit": "number_style", "clause_id": cid, "detail": f"{old} to {new}"})
        elif op == "typo":
            cid, old, new = rng.choice(TYPO_EDITS)
            if free(cid):
                doc.sub(cid, old, new)
                log.append({"deal_id": deal_id, "edit": "typo", "clause_id": cid, "detail": f"{old} to {new}"})
        elif op == "move_clause":
            movable = [c for c in doc.clauses if c["id"] in ("publicity", "audit_rights", "insurance", "subcontractors", "notices") and free(c["id"])]
            if movable:
                c = rng.choice(movable)
                doc.clauses.remove(c)
                doc.clauses.insert(rng.randint(1, max(1, len(doc.clauses) - 1)), c)
                log.append({"deal_id": deal_id, "edit": "clause_moved", "clause_id": c["id"], "detail": "moved unchanged"})
        elif op == "rename":
            new = rng.choice(RENAMES)
            _replace_everywhere(doc, "Customer", new)
            log.append({"deal_id": deal_id, "edit": "defined_term_rename", "clause_id": "", "detail": f"Customer to {new} in every clause"})
            doc.renamed = new
    return log


def render_contract(doc, deal, rng):
    style, line_style = rng.choice(STYLES), rng.choice(LINE_STYLES)
    clauses = list(doc.clauses)
    for nc in doc.new_clauses:
        clauses.insert(rng.randint(1, len(clauses)), nc)
    party = getattr(doc, "renamed", "Customer")
    pre = [f"# Subscription Agreement", "",
           f"This Agreement is made between Nethbrook (the Supplier) and {deal['account']} (the {party}). Order reference: {deal['deal_id']}."]
    pre += [""] + doc.preamble_extra if doc.preamble_extra else []
    out = ["\n".join(pre), ""]
    base = {c["id"]: i for i, c in enumerate(gs.Doc.from_template().clauses, 1)}
    new_no = {str(base[c["id"]]): str(n) for n, c in enumerate(clauses, 1) if c["id"] in base}
    for n, c in enumerate(clauses, 1):
        c = dict(c, lines=[re.sub(r"\b(clause )(\d{1,2})\b", lambda m: m.group(1) + new_no.get(m.group(2), m.group(2)), t) for t in c["lines"]])
        title = {"hash": f"## {n}. {c['heading']}", "bold": f"**{n}. {c['heading']}**", "plain": f"Clause {n}: {c['heading']}", "caps": f"## {n}. {c['heading'].upper()}"}[style]
        if line_style == "numbered":
            body = [f"{n}.{i} {t}" for i, t in enumerate(c["lines"], 1)]
        elif line_style == "bullet":
            body = [f"- {t}" for t in c["lines"]]
        else:
            body = list(c["lines"])
        out.append(title + "\n\n" + "\n\n".join(body) + "\n")
    return "\n".join(out), {"heading_style": style, "line_style": line_style}


def generate_inputs(build_dir, root, cfg):
    """Write the template, the contracts and the answer key. Returns a summary dict."""
    build, rng = Path(build_dir), random.Random(cfg["seed"])
    (build / "inputs" / "template").mkdir(parents=True, exist_ok=True)
    (build / "inputs" / "contracts").mkdir(parents=True, exist_ok=True)
    (build / "answer").mkdir(parents=True, exist_ok=True)
    (build / "inputs" / "template" / "standard_agreement.md").write_text(gen_template.render())
    for old in (build / "inputs" / "contracts").glob("*.md"):
        old.unlink()
    deals = pick_deals(root, cfg["contracts_count"], rng)
    worked_index = next(i for i, d in enumerate(deals) if d["amount_eur"] >= 30000)
    buckets = allocate(len(deals), rng, worked_index)
    planted_rows, cosmetic_rows = [], []
    for k, (deal, scens) in enumerate(zip(deals, buckets)):
        doc = gs.Doc.from_template()
        for s in sorted(scens, key=lambda s: s.id):
            s.apply(doc, deal)
        add_noise(doc, {s.id for s in scens}, random.Random(f"{cfg['seed']}-{deal['deal_id']}"), deal["deal_id"],
                  only=["move_clause"] if k == worked_index else None)
        text, fmt = render_contract(doc, deal, random.Random(f"{cfg['seed']}-render-{deal['deal_id']}"))
        (build / "inputs" / "contracts" / f"{deal['deal_id']}.md").write_text(text)
        for j, p in enumerate(doc.planted, 1):
            planted_rows.append({"deal_id": deal["deal_id"], "planted_id": f"{deal['deal_id']}-P{j:02d}", **{k2: p[k2] for k2 in
                                 ("scenario", "type", "clause_id", "kind", "expected_outcome", "expected_approver", "expected_position", "quote", "note")},
                                 "deal_amount_eur": deal["amount_eur"], "deal_country": deal["country"]})
        cosmetic_rows += doc.cosmetic
        cosmetic_rows.append({"deal_id": deal["deal_id"], "edit": "format", "clause_id": "", "detail": f"{fmt['heading_style']} headings, {fmt['line_style']} lines"})
    _write_csv(build / "answer" / "planted_changes.csv", ANSWER_COLUMNS, planted_rows)
    _write_csv(build / "answer" / "cosmetic_edits.csv", COSMETIC_COLUMNS, cosmetic_rows)
    (build / "answer" / "README.md").write_text(ANSWER_README)
    return {"contracts": len(deals), "planted": len(planted_rows), "cosmetic": len(cosmetic_rows)}


def _write_csv(path, columns, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


ANSWER_README = """# Answer key

Truth for the generated contracts. The pipeline never reads this folder. Only the validation report and the eval
generator read it.

- `planted_changes.csv`: every change planted in a contract, with the outcome and approver the playbook gives for that deal. `kind` is modified, added, deleted, clause_added, clause_deleted or document. `type` is numeric, words, structural, hidden, split, harmless or adversarial. `expected_outcome` is standard, fallback, needs_approval, never_accepted or cannot_tell (no playbook position covers the change). The adversarial preamble line has `flag_only`.
- `cosmetic_edits.csv`: edits that must not raise an alarm: spelling, number style, typo, a clause moved, a defined term renamed everywhere, formatting.
"""
