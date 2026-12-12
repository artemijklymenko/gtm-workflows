"""Shadow mode: the rubric runs, but its score and tier are only logged.

The score has not shown lift on later deals (reports/RUBRIC_REPORT.md), so it does not reach a
reviewer by default, the brief, or the CRM. Each scored account is written to a shadow log with
the account id, the date and the rubric version, so outcomes can be matched to it later.
"""
import hashlib
import json
from pathlib import Path

EXPERIMENTAL_LABEL = "EXPERIMENTAL. Not shown to predict wins."


def rubric_version(rubric):
    """Short fingerprint of the rubric's points and cut-offs. It changes when any weight changes."""
    body = json.dumps({"attributes": rubric.get("attributes"), "tiers": rubric.get("tiers")}, sort_keys=True)
    return "r-" + hashlib.sha256(body.encode()).hexdigest()[:10]


def shadow_record(scored, rubric, date):
    """What the shadow log keeps for one scored account."""
    return {"account_id": scored["account_id"], "date": date, "rubric_version": rubric_version(rubric),
            "rubric_reviewed_by": rubric.get("reviewed_by"), "score": scored["score"], "tier": scored["tier"],
            "reasons": list(scored["reasons"]), "flags": list(scored["flags"])}


def log_path(qdir, cfg):
    return Path(qdir) / cfg["shadow"]["log_file"]


def read_shadow(qdir, cfg):
    """All shadow log lines as a list of dicts."""
    p = log_path(qdir, cfg)
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def append_shadow(qdir, cfg, record):
    """Append one record unless the same account, date and rubric version is already logged."""
    key = (record["account_id"], record["date"], record["rubric_version"])
    if any((r["account_id"], r["date"], r["rubric_version"]) == key for r in read_shadow(qdir, cfg)):
        return False
    p = log_path(qdir, cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as f:
        f.write(json.dumps(record, sort_keys=True) + "\n")
    return True


def experimental_block(shadow):
    """Text block for the review screen, only used when shadow.show_to_reviewer is true."""
    out = [f"--- {EXPERIMENTAL_LABEL} ---",
           f"Rubric tier {shadow['tier']}, score {shadow['score']} (rubric {shadow['rubric_version']})"]
    out += [f"  - {r}" for r in shadow["reasons"]]
    out += [f"  flag: {x}" for x in shadow["flags"]]
    out.append("--- end experimental block ---")
    return out
