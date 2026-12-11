"""Command-line review tool.

  python -m acctscore.review_cli list [pending|approved|rejected]
  python -m acctscore.review_cli show P-A0001
  python -m acctscore.review_cli approve P-A0001 --reviewer mina.okafor [--reason TEXT]
  python -m acctscore.review_cli edit P-A0001 --reviewer mina.okafor --field summary --value TEXT
  python -m acctscore.review_cli reject P-A0001 --reviewer mina.okafor --reason TEXT
Add --queue FOLDER to use another queue folder.
"""
import argparse
import json
import sys

from . import queue as q
from .config import load_config
from .shadow import experimental_block


def render(status, p, cfg=None):
    """A proposal as the reviewer sees it. The shadow score is shown only if config says so."""
    cfg = cfg or load_config()
    b = p["brief"]
    out = [f"{p['proposal_id']}  [{status}]  account {p['account_id']}"]
    out += [f"  account note: {x}" for x in p["facts"].get("account_notes", [])]
    if cfg["shadow"]["show_to_reviewer"] and p.get("shadow"):
        out += [""] + experimental_block(p["shadow"])
    out += ["", f"BRIEF ({'OFFLINE STAND-IN' if b['_meta']['is_standin'] else b['_meta']['writer']})",
            b["headline"], b["summary"]]
    out += ["Questions:"] + [f"  - {x}" for x in b["questions_for_first_call"]]
    out += [f"Signal to consider: {b['signal_to_consider']}", f"Missing facts: {b['missing_facts']}", "",
            f"CHECKS: {'PASSED' if p['checks']['passed'] else 'FAILED'} (attempts: {p['attempts']})"]
    out += [f"  - {f['check']}: {f['detail']}" for f in p["checks"]["failures"]]
    out += ["", "FIELDS THAT WOULD BE WRITTEN TO THE CRM ON APPROVAL:", json.dumps(p["fields_to_write"], indent=2)]
    if p.get("decision"):
        out += ["", f"DECISION: {p['decision']}"]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="review_cli")
    ap.add_argument("action", choices=["list", "show", "approve", "edit", "reject"])
    ap.add_argument("target", nargs="?")
    ap.add_argument("--reviewer")
    ap.add_argument("--reason", default="")
    ap.add_argument("--field")
    ap.add_argument("--value")
    ap.add_argument("--queue")
    a = ap.parse_args(argv)
    cfg = load_config()
    qdir = a.queue or q.default_dir(cfg)
    try:
        if a.action == "list":
            status = a.target or "pending"
            for pid in q.list_items(qdir, status):
                _, p = q.find(qdir, pid)
                print(f"{pid}  account {p['account_id']}  checks {'ok' if p['checks']['passed'] else 'FAILED'}")
        elif a.action == "show":
            st, p = q.find(qdir, a.target)
            print(render(st, p, cfg))
        elif a.action == "approve":
            q.approve(qdir, a.target, a.reviewer, cfg, a.reason)
            print(f"{a.target} approved by {a.reviewer}")
        elif a.action == "reject":
            q.reject(qdir, a.target, a.reviewer, cfg, a.reason)
            print(f"{a.target} rejected by {a.reviewer}")
        elif a.action == "edit":
            try:
                value = json.loads(a.value)      # lists and null are given as JSON
            except (TypeError, ValueError):
                value = a.value
            p = q.edit(qdir, a.target, a.reviewer, a.field, value, cfg)
            print(f"{a.target} edited; checks {'passed' if p['checks']['passed'] else 'FAILED'}")
    except q.QueueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
