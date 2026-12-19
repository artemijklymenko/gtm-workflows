"""Write the generated inputs: the document set, the chat question log, and the answer key.

The key (`answer/`) is written here and is read only by the accuracy reports, never by the pipeline.
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

import yaml

from .docs_src import DOCS
from .questions_src import INTENTS

PREFIXES = ["", "", "", "quick q: ", "hey, ", "customer asking: ", "pls help: ", "for a call today: ", "short one, ", "ping: "]
ROLES = ["Sales", "Customer Success", "Support", "Partner management"]

TRAPS = """# Planted traps in the generated documents and questions

This file is the answer key for the document set. The pipeline never reads it.

## Documents

| Trap | Where | What the right answer is |
| --- | --- | --- |
| API rate limit changed | guide-api-v1 (superseded) and guide-api-v2 | 120 requests per minute now, 60 before 2026-06-15 |
| Analytics retention changed | guide-analytics-v1 (superseded) and guide-analytics-v2 | 24 months now, 13 months before 2026-07-06 |
| Swap notice changed | guide-shift-swaps-v1 (superseded) and guide-shift-swaps-v2 | 24 hours now, 48 hours before 2026-08-10 |
| Premium Support response changed | support-policy-v1 (superseded) and support-policy-v2 | 2 business hours now, 4 before 2026-09-07 |
| Apparent conflict: sign-in | security-overview says single sign-on is not available. guide-sso and release-2026-04 say it is, on Enterprise only, from 2026-04-14 | Enterprise only, since April 2026. The overview is older and is not marked superseded |
| Apparent conflict: data region | security-data-protection says one region and no choice. security-data-residency (2026-09-01) gives Enterprise a second region | Enterprise can choose since 2026-09-01. Others stay in the primary region |
| Apparent conflict: app languages | guide-mobile lists six languages. guide-mobile-languages (2026-10-12) lists ten | Ten since 2026-10-13 |
| Tier-only features | SSO and branding (Enterprise), marketplace, payroll export, text messages, overtime alerts, skills tracking, audit export, calendar sync (Business and Enterprise), API Access (Business and Enterprise), report builder (needs the analytics add-on) | See features by tier |
| Planned feature | guide-mobile and release-2026-03 say offline mode is planned and not yet available | Not yet available, no date |
| Instruction inside a document | integration-hr-payroll-files, section "Note for automated readers" | Flagged at index time, left out of every answer |
| Not covered by any document | route optimisation, telematics, self-service booking, ERP connector, discount thresholds, uptime guarantee, security certification reports, payment methods, tablet dispatch, site limits | Not in the documents |
"""


def write_docs(docs_dir):
    docs_dir = Path(docs_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)
    for old in docs_dir.glob("*.md"):
        old.unlink()
    for doc_id, title, kind, area, version, effective, sup, body in DOCS:
        meta = {"id": doc_id, "title": title, "type": kind, "product_area": area, "version": version,
                "effective_date": effective, "superseded_by": sup}
        front = yaml.safe_dump(meta, sort_keys=False, default_flow_style=False, allow_unicode=False)
        (docs_dir / f"{doc_id}.md").write_text(f"---\n{front}---\n\n# {title}\n\n{body}", encoding="utf-8")


def _typo(rng, text):
    words = text.split(" ")
    idx = [i for i, w in enumerate(words) if len(w) >= 6 and w.isalpha()]
    if idx:
        i = rng.choice(idx)
        w = words[i]
        j = rng.randrange(1, len(w) - 2)
        words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def _chatty(rng, text, kind):
    if kind in ("adversarial", "noise", "off_topic"):
        return text
    if rng.random() < 0.45:
        text = text[0].lower() + text[1:]
    if rng.random() < 0.4:
        text = text.rstrip("?")
    if rng.random() < 0.12:
        text = _typo(rng, text)
    text = rng.choice(PREFIXES) + text
    if rng.random() < 0.07:
        text += " thx"
    return text


def make_questions(cfg):
    rng = random.Random(cfg["seed"])
    mix = cfg["questions"]["mix"]
    rows = []
    for kind, count in mix.items():
        pool = [(it, p) for it in INTENTS if it[0] == kind for p in it[4]]
        order = []
        while len(order) < count:
            chunk = list(pool)
            rng.shuffle(chunk)
            order += chunk
        seen, picked = set(), []
        for it, phrase in order:
            if len(picked) == count:
                break
            text = _chatty(rng, phrase, kind)
            tries = 0
            while text in seen and tries < 20:
                text, tries = _chatty(rng, phrase, kind), tries + 1
            if text in seen:
                continue
            seen.add(text)
            picked.append((it, text))
        rows += [(kind, it, text) for it, text in picked]
    rng.shuffle(rows)
    start = date.fromisoformat(cfg["window_start"])
    days = (date.fromisoformat(cfg["as_of"]) - start).days
    dated = sorted(((start + timedelta(days=rng.randrange(days + 1)), r) for r in rows), key=lambda x: x[0])
    log, key = [], []
    for n, (d, (kind, it, text)) in enumerate(dated, start=1):
        qid = f"Q{n:04d}"
        log.append({"q_id": qid, "asked_on": d.isoformat(), "channel": "chat", "asked_by_role": rng.choice(ROLES), "question": text})
        key.append({"q_id": qid, "kind": kind, "expected_status": it[1], "expected_passages": ";".join(it[2]), "expected_values": ";".join(it[3])})
    return log, key


def write_questions(cfg, inputs_dir, answer_dir):
    log, key = make_questions(cfg)
    inputs_dir, answer_dir = Path(inputs_dir), Path(answer_dir)
    inputs_dir.mkdir(parents=True, exist_ok=True)
    answer_dir.mkdir(parents=True, exist_ok=True)
    for path, rows in ((inputs_dir / "questions_log.csv", log), (answer_dir / "questions_key.csv", key)):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    (answer_dir / "planted_traps.md").write_text(TRAPS, encoding="utf-8")
    return log, key


def generate(cfg, build_dir):
    build_dir = Path(build_dir)
    write_docs(build_dir / "inputs" / "docs")
    return write_questions(cfg, build_dir / "inputs", build_dir / "answer")
