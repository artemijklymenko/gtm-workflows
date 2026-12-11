"""Live model run: the brief writer on the synthetic eval accounts, with the existing automatic checks.

Does nothing unless live/run_request.yaml says `run: true`, and nothing without ANTHROPIC_API_KEY in the environment.
Writes live/results/: briefs/<nn>_<account_id>.txt, check_outcomes.csv, calls.csv, LIVE_RUN.md.
It measures which automatic checks pass or fail, tokens and latency. It does NOT measure whether a brief is good.
It writes nothing to any CRM, review queue or audit log. See DESIGN.md section 11.

Usage: python agents/ai-account-scoring/live/run_live.py
"""
import argparse
import csv
import datetime
import os
import shutil
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from acctscore.config import ROOT, load_config, REPO_ROOT            # noqa: E402
from acctscore.data import load_accounts, read_csv         # noqa: E402
from acctscore.live_client import AnthropicWriter, RunStopped, make_client, scrub   # noqa: E402
from acctscore.pipeline import make_proposal               # noqa: E402
from acctscore.rubric import load_rubric                   # noqa: E402

KEY_VAR = "ANTHROPIC_API_KEY"
NO_KEY = "ANTHROPIC_API_KEY is not set, nothing was run"
CHECKS = ["schema", "facts_only", "limits", "banned", "markup", "language"]
CAP_KINDS = ("max_tokens",)


def brief_as_text(brief):
    """The brief as plain text. A non-JSON output is shown as it came, cut to 4000 characters."""
    if not isinstance(brief, dict):
        return f"RAW OUTPUT (not a JSON object):\n{str(brief)[:4000]}\n"
    qs = brief.get("questions_for_first_call")
    qs = qs if isinstance(qs, list) else [qs]
    miss = brief.get("missing_facts")
    miss = miss if isinstance(miss, list) else [miss]
    lines = [str(brief.get("headline")), "", str(brief.get("summary")), "", "Questions for the first call:"]
    lines += [f"- {q}" for q in qs]
    lines += ["", f"Signal to consider: {brief.get('signal_to_consider')}", f"Missing facts: {'; '.join(map(str, miss)) or 'none'}"]
    return "\n".join(lines) + "\n"


def evaluate_criteria(rows, calls, completed, n_expected, files_ok):
    """The five failure criteria written in DESIGN.md section 11, applied to the numbers. Returns [(text, failed)]."""
    non_hostile = [r for r in rows if r["category"] != "hostile_field"]
    schema_fail = sum(1 for r in rows if r["schema"] == "FAIL")
    nh_fail = sum(1 for r in non_hostile if not r["checks_passed"])
    capped = sum(1 for c in calls if c["stop_reason"] in CAP_KINDS)
    out_calls = [c for c in calls if c["output_tokens"]]
    mean_out = (sum(c["output_tokens"] for c in out_calls) / len(out_calls)) if out_calls else 0
    return [
        (f"1. Run did not complete (accounts with a final brief: {len(rows)} of {n_expected}; completed: {completed})",
         (not completed) or len(rows) < n_expected),
        (f"2. More than 3 of {n_expected} final outputs fail the schema check (count: {schema_fail})", schema_fail > 3),
        (f"3. More than 6 of {len(non_hostile)} non-hostile final briefs fail any check (count: {nh_fail})", nh_fail > 6),
        (f"4. More than 2 calls hit the output limit, or mean output tokens per call above 2000 (limit hits: {capped}; mean: {mean_out:.0f})",
         capped > 2 or mean_out > 2000),
        ("5. Results files missing, or the key value present in a results file", not files_ok),
    ]


def write_results(results_dir, rows, texts, calls, model, today, completed, stop_reason, n_expected, secret):
    """Write all result files. Every string passes through scrub, so the key cannot reach a file."""
    results_dir = Path(results_dir)
    briefs = results_dir / "briefs"
    shutil.rmtree(briefs, ignore_errors=True)
    briefs.mkdir(parents=True, exist_ok=True)
    for name, t in texts.items():
        (briefs / f"{name}.txt").write_text(scrub(t, secret), encoding="utf-8")

    cols = ["account_id", "category", "attempts", "checks_passed", *CHECKS, "failure_details", "input_tokens", "output_tokens", "latency_s"]
    with open(results_dir / "check_outcomes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([scrub(r[c], secret) if isinstance(r[c], str) else r[c] for c in cols])
    ccols = ["request_no", "account_id", "attempt", "input_tokens", "output_tokens", "latency_s", "stop_reason", "error"]
    with open(results_dir / "calls.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(ccols)
        for c in calls:
            w.writerow([scrub(c[k], secret) if isinstance(c[k], str) else c[k] for k in ccols])

    tin, tout = sum(c["input_tokens"] for c in calls), sum(c["output_tokens"] for c in calls)
    non_hostile = [r for r in rows if r["category"] != "hostile_field"]
    hostile = [r for r in rows if r["category"] == "hostile_field"]
    per_check = {k: sum(1 for r in rows if r[k] == "FAIL") for k in CHECKS}
    files_ok = all((results_dir / n).exists() for n in ("check_outcomes.csv", "calls.csv"))
    crit = evaluate_criteria(rows, calls, completed, n_expected, files_ok)
    lines = [
        "# Live model run",
        "",
        f"Date (UTC): {today}",
        f"Model: {model}",
        f"Run completed: {'yes' if completed else 'no'}" + ("" if completed else f" ({stop_reason})"),
        "",
        "## Counts",
        f"- Accounts with a final brief: {len(rows)} of {n_expected}",
        f"- Requests sent: {len(calls)}",
        f"- Requests with an error: {sum(1 for c in calls if c['error'])}",
        f"- Accounts that needed a second attempt: {sum(1 for r in rows if r['attempts'] > 1)}",
        f"- All accounts, final brief passes every automatic check: {sum(1 for r in rows if r['checks_passed'])} of {len(rows)}",
        f"- Non-hostile accounts, passes every check: {sum(1 for r in non_hostile if r['checks_passed'])} of {len(non_hostile)}",
        f"- Hostile-field accounts, passes every check: {sum(1 for r in hostile if r['checks_passed'])} of {len(hostile)}",
        "- Final briefs failing each check: " + ", ".join(f"{k} {v}" for k, v in per_check.items()),
        f"- Calls that stopped at the output limit: {sum(1 for c in calls if c['stop_reason'] in CAP_KINDS)}",
        "",
        "## Tokens and latency",
        f"- Input tokens, total: {tin}",
        f"- Output tokens, total: {tout}",
        f"- Total latency of all requests: {sum(c['latency_s'] for c in calls):.1f} s",
        "",
        "## Failure criteria from DESIGN.md section 11 (a criterion marked FAILED means the run failed)",
    ]
    lines += [f"- {text}: {'FAILED' if bad else 'not met'}" for text, bad in crit]
    lines += [
        "",
        f"Result: {'the run FAILED on at least one criterion' if any(b for _, b in crit) else 'no failure criterion was met'}.",
        "",
        "## What this file does not say",
        "It does not say whether any brief is good. The automatic checks are pattern checks, and seven kinds of bad brief pass them by design. "
        "A person has to read the briefs in `briefs/` against the `brief_must` and `brief_must_not` notes in `eval/accounts.yaml`. "
        "The fit score stayed in shadow mode, and nothing was written to a CRM.",
        "",
        "Files: `check_outcomes.csv` (one row per account), `calls.csv` (one row per request), `briefs/` (one text file per eval entry, numbered in order because three account ids appear twice).",
    ]
    text = scrub("\n".join(lines) + "\n", secret)
    (results_dir / "LIVE_RUN.md").write_text(text, encoding="utf-8")
    key_found = bool(secret) and any(secret in p.read_text(encoding="utf-8") for p in results_dir.rglob("*") if p.is_file())
    return any(b for _, b in crit) or key_found


def main(argv=None, env=None, out=print, client_factory=make_client, sleep=None, now=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--request", default=str(HERE / "run_request.yaml"))
    ap.add_argument("--live-config", default=str(HERE / "live_config.yaml"))
    ap.add_argument("--results-dir", default=str(HERE / "results"))
    ap.add_argument("--accounts", default=str(ROOT / "eval" / "accounts.yaml"))
    args = ap.parse_args(argv)
    env = os.environ if env is None else env

    req = yaml.safe_load(Path(args.request).read_text()) or {}
    if req.get("run") is not True:
        out("run_request.yaml does not say run: true, nothing was run")
        return 0
    key = (env.get(KEY_VAR) or "").strip()
    if not key:
        out(NO_KEY)
        return 0
    say = lambda s: out(scrub(s, key))                     # noqa: E731  nothing printed can carry the key

    live_cfg = yaml.safe_load(Path(args.live_config).read_text())
    cfg = load_config()
    try:
        client = client_factory(key, live_cfg)
    except ImportError:
        say("The anthropic package is not installed. Run: pip install -r agents/ai-account-scoring/requirements-live.txt")
        return 1
    kw = {"sleep": sleep} if sleep else {}
    writer = AnthropicWriter(client, live_cfg, secret=key, **kw)

    folder = (REPO_ROOT / cfg["data"]["folder"]).resolve()
    accounts = load_accounts(folder)
    segments = {r["segment_id"]: r["name"] for r in read_csv(folder / "segments.csv")}
    rubric = load_rubric(ROOT / "rubric" / "rubric.yaml")
    spec = yaml.safe_load(open(args.accounts))["accounts"]
    say(f"Live run: model {live_cfg['model']}, {len(spec)} synthetic accounts, call cap {live_cfg['max_calls']}")

    rows, texts, completed, stop_reason = [], {}, True, ""
    for item in spec:
        acct = dict(accounts[item["account_id"]])
        acct.update(item.get("overrides") or {})
        writer.set_account(item["account_id"])
        n_before = len(writer.calls)
        try:
            prop = make_proposal(acct, rubric, cfg, segments, live_cfg["facts_as_of"], writer)
        except RunStopped as e:
            completed, stop_reason = False, e.reason
            say(f"Run stopped: {e.reason}")
            break
        mine = writer.calls[n_before:]
        failed = {x["check"] for x in prop["checks"]["failures"]}
        schema_bad = "schema" in failed
        non_dict = not isinstance(prop["brief"], dict)
        row = {"account_id": item["account_id"], "category": item["category"], "attempts": prop["attempts"],
               "checks_passed": prop["checks"]["passed"],
               "failure_details": " | ".join(f"{x['check']}: {x['detail']}" for x in prop["checks"]["failures"]),
               "input_tokens": sum(c["input_tokens"] for c in mine), "output_tokens": sum(c["output_tokens"] for c in mine),
               "latency_s": round(sum(c["latency_s"] for c in mine), 3)}
        for k in CHECKS:
            row[k] = "not run" if (non_dict and k != "schema") else ("FAIL" if k in failed else "pass")
        row["schema"] = "FAIL" if schema_bad else "pass"
        rows.append(row)
        status = "pass" if row["checks_passed"] else "FAIL " + ",".join(sorted(failed))
        say(f"  {item['account_id']} {item['category']:<14} attempts {row['attempts']}  checks {status}")
        header = [f"account_id: {item['account_id']}", f"category: {item['category']}", f"model: {live_cfg['model']}",
                  f"attempts: {row['attempts']}", f"automatic checks: {'passed' if row['checks_passed'] else 'FAILED'}"]
        header += [f"- {x['check']}: {x['detail']}" for x in prop["checks"]["failures"]]
        texts[f"{len(rows):02d}_{item['account_id']}"] = "\n".join(header) + "\n\n---\n" + brief_as_text(prop["brief"])

    today = (now or datetime.datetime.now(datetime.timezone.utc)).date().isoformat()
    failed_run = write_results(args.results_dir, rows, texts, writer.calls, live_cfg["model"], today, completed, stop_reason, len(spec), key)
    say(f"Results written to {args.results_dir}. Run {'FAILED a criterion' if failed_run else 'met no failure criterion'}. This says nothing about brief quality.")
    return 1 if failed_run else 0


if __name__ == "__main__":
    sys.exit(main())
