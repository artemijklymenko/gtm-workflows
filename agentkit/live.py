"""Run a build's eval set and demo against the live model, once, only when asked.

    python -m agentkit.live <build folder from the repo root>        e.g. agents/meeting-to-crm

Reads `<build>/live/run_request.yaml` (`run: true`, `date: 2026-12-11`) and `<build>/live/live_config.yaml`
(model, max_calls, max_output_tokens_per_run, timeout_seconds, transient_retries, entry_module, ...).
Does nothing, and writes nothing, unless the request says `run: true` and ANTHROPIC_API_KEY is in the environment.

The build exposes `live_entry(client) -> dict` in the module named by `entry_module` (imported with the build folder
first on sys.path). It returns {"scorecard": <evals.scorecard dict>, "notes": <optional text>}. Writes, under
`<build>/live/results/`: recording.jsonl (every request and response), scorecard.md, scorecard.json and run_summary.json.
Only synthetic inputs may be sent. The date comes from the request file, never from the clock.

Protects against: a live run starting by accident (two switches), an unbounded run (caps in the client), a key in a
result file. Does not protect against a build whose `live_entry` sends real data. Review the entry module.
"""
import importlib
import json
import os
import re
import sys
from pathlib import Path

import yaml

from .evals import render_scorecard_md
from .model import AuthStop, CallCapReached, FatalModelError, LiveClient, ModelError, RunStopped, scrub

KEY_VAR = "ANTHROPIC_API_KEY"
RESULT_FILES = ("recording.jsonl", "scorecard.md", "scorecard.json", "run_summary.json")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
NOT_REQUESTED = "run_request.yaml does not say run: true, nothing was run"
NO_KEY = f"{KEY_VAR} is not set, nothing was run"


class LiveSetupError(Exception):
    """The request, config or entry module is wrong."""


def _load_yaml(path, what):
    p = Path(path)
    if not p.is_file():
        raise LiveSetupError(f"{what} not found: {p}")
    try:
        data = yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        raise LiveSetupError(f"{what} is not valid YAML: {str(e)[:120]}")
    if not isinstance(data, dict):
        raise LiveSetupError(f"{what} must be a mapping")
    return data


def _entry(build, cfg):
    name, func = cfg.get("entry_module"), cfg.get("entry_function", "live_entry")
    if not isinstance(name, str) or not name.strip():
        raise LiveSetupError("live_config.yaml needs entry_module")
    sys.modules.pop(name, None)                      # always load the module that belongs to this build folder
    sys.path.insert(0, str(build))
    try:
        try:
            module = importlib.import_module(name)
        except ImportError as e:
            raise LiveSetupError(f"entry module {name!r} cannot be imported: {type(e).__name__}")
    finally:
        sys.path.remove(str(build))
    fn = getattr(module, func, None)
    if not callable(fn):
        raise LiveSetupError(f"entry module {name!r} has no function {func!r}")
    return fn


def run_live(build_dir, env=None, sdk=None):
    """Run the live entry for a build. Returns {"ran": bool, "reason": str, ...}. `sdk` is a stub for tests."""
    env = os.environ if env is None else env
    build = Path(build_dir).resolve()
    live_dir = build / "live"
    if not (live_dir / "run_request.yaml").is_file():
        return {"ran": False, "reason": "run_request.yaml not found, nothing was run"}
    request = _load_yaml(live_dir / "run_request.yaml", "run_request.yaml")
    if request.get("run") is not True:
        return {"ran": False, "reason": NOT_REQUESTED}
    key = env.get(KEY_VAR, "")
    if not key:
        return {"ran": False, "reason": NO_KEY}
    date = str(request.get("date", ""))
    if not DATE_RE.fullmatch(date):
        raise LiveSetupError("run_request.yaml needs date: YYYY-MM-DD (the run never reads the clock)")
    cfg = _load_yaml(live_dir / "live_config.yaml", "live_config.yaml")
    entry = _entry(build, cfg)

    results = live_dir / "results"
    try:
        client = LiveClient(cfg, key, client=sdk, recording_path=results / "recording.jsonl")
    except ModelError as e:
        raise LiveSetupError(str(e))
    results.mkdir(parents=True, exist_ok=True)
    for name in RESULT_FILES:                               # a new run replaces the old one, never mixes with it
        (results / name).unlink(missing_ok=True)

    stop, detail, outcome = "completed", "", None
    try:
        outcome = entry(client)
        if not isinstance(outcome, dict) or not isinstance(outcome.get("scorecard"), dict) or "checks" not in outcome["scorecard"]:
            stop, detail, outcome = "entry_returned_no_scorecard", "live_entry must return {'scorecard': <evals.scorecard dict>}", None
    except CallCapReached as e:
        stop, detail = "call_cap_reached", e.reason
    except AuthStop as e:
        stop, detail = "auth_stop", e.reason
    except FatalModelError as e:
        stop, detail = "fatal_error", e.reason
    except RunStopped as e:
        stop, detail = "run_stopped", e.reason
    except Exception as e:                                   # noqa: BLE001  the build's entry is not trusted to be clean
        stop, detail = "entry_error", f"{type(e).__name__}"

    notes = scrub(outcome.get("notes", ""), key) if outcome else ""
    if outcome:
        sc = outcome["scorecard"]
        (results / "scorecard.json").write_text(scrub(json.dumps(sc, sort_keys=True, indent=2), key) + "\n")
        md = render_scorecard_md(sc, "Live scorecard") + (f"\n{notes}\n" if notes else "")
    else:
        md = f"# Live scorecard\n\nThe run stopped before it finished ({stop}). No scorecard was produced.\n"
    (results / "scorecard.md").write_text(scrub(md, key))
    summary = {"build": build.name, "model": cfg["model"], "date": date, "calls": client.calls,
               "input_tokens": client.input_tokens, "output_tokens": client.output_tokens, "stop_reason": stop,
               "detail": scrub(detail, key), "last_model_stop_reason": client.stop_reasons[-1] if client.stop_reasons else ""}
    (results / "run_summary.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    return {"ran": True, "reason": stop, "summary": summary}


def main(argv=None):
    from .paths import repo_root
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: python -m agentkit.live <build folder from the repo root>")
        return 2
    root = repo_root()
    build = (root / args[0]).resolve()
    try:
        build.relative_to(root)
    except ValueError:
        print(f"build folder must be inside the repository: {args[0]}")
        return 2
    if not build.is_dir():
        print(f"build folder not found: {args[0]}")
        return 2
    try:
        result = run_live(build)
    except LiveSetupError as e:
        print(f"live run not started: {scrub(e, os.environ.get(KEY_VAR))}")
        return 2
    if not result["ran"]:
        print(result["reason"])
        return 0
    s = result["summary"]
    print(f"live run {result['reason']}: {s['calls']} calls, {s['input_tokens']} input and {s['output_tokens']} output tokens")
    return 0 if result["reason"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
