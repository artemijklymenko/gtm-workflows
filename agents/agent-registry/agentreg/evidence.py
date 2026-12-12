"""Find and read the evidence each agent leaves behind. Every function copes with a missing or broken piece.

Nothing here names an agent or a fixed path inside an agent folder beyond the conventions the shared library sets
(`agent.yaml`, `live/`, `out/`, audit logs, approval queue files). A piece that cannot be found comes back as None
or an empty list with a reason, and the caller reports it as missing evidence.
"""
import json
import re
from collections import Counter
from pathlib import Path

import yaml

from agentkit.audit import verify as verify_audit
from agentkit.manifest import ManifestError, load_manifest
from agentreg.scan import scan_agent

ID_FILE = re.compile(r"^P-[A-Za-z0-9]+\.json$")
QUEUE_KEYS = ("id", "status", "action")


def agent_folders(root):
    """Folders under agents/ that are agent builds: they have an agent.yaml, or a build.yaml that does not say ai_step false."""
    out = []
    base = Path(root) / "agents"
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        if not d.is_dir():
            continue
        if (d / "agent.yaml").is_file():
            out.append(d)
            continue
        meta = _yaml(d / "build.yaml")
        if isinstance(meta, dict) and meta.get("group", "agents") == "agents" and meta.get("ai_step", True) is not False:
            out.append(d)
    return out


def _yaml(path):
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return None


def _json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def load_agent_manifest(folder):
    """(manifest or None, list of problems)."""
    try:
        return load_manifest(Path(folder) / "agent.yaml"), []
    except ManifestError as e:
        return None, e.problems


def raw_manifest(folder):
    """The manifest as written, even when it fails validation, so the gate can still look at it."""
    data = _yaml(Path(folder) / "agent.yaml")
    return data if isinstance(data, dict) else {}


# ---- scorecards -----------------------------------------------------------------------------------------------

def _normalise(sc):
    keys = ("verdict", "total", "passed", "pass_rate", "checks", "by_step", "by_tag", "pass_bar")
    if not isinstance(sc, dict) or not isinstance(sc.get("checks"), list):
        return None
    return {k: sc.get(k) for k in keys}


def parse_scorecard_md(text):
    """Read the checks table of a scorecard written by agentkit.evals.render_scorecard_md. None when it is not there."""
    m = re.search(r"Verdict against the declared bar: \*\*(\w+)\*\*\. (\d+) of (\d+) cases passed", text)
    if not m:
        return None
    checks = []
    for row in re.findall(r"^\| ([\w:]+) \| ([\d.]+)% \| ([\d.]+|n/a)%? \| (yes|no) \|$", text, re.M):
        name, bar, actual, ok = row
        checks.append({"name": name, "bar": float(bar) / 100, "actual": None if actual == "n/a" else float(actual) / 100, "ok": ok == "yes"})
    steps = {}
    for name, n, k, rate in re.findall(r"^\| (\w+) \| (\d+) \| (\d+) \| ([\d.]+)% \|$", text, re.M):
        if name not in ("Check", "Step", "Tag") and not any(c["name"] == f"tag:{name}" for c in checks):
            steps[name] = {"n": int(n), "passed": int(k), "pass_rate": float(rate) / 100}
    total = int(m.group(3))
    return {"verdict": m.group(1), "total": total, "passed": int(m.group(2)), "pass_rate": int(m.group(2)) / total if total else 0.0,
            "checks": checks, "by_step": {s: v for s, v in steps.items() if any(c["name"] == f"step:{s}" for c in checks) or True},
            "by_tag": {}, "pass_bar": None}


def find_scorecard(folder, manifest):
    """The baseline scorecard: {'source', 'kind', 'baseline', 'live_in_file', 'note'}. 'baseline' is None when nothing was found."""
    folder = Path(folder)
    declared = None
    if isinstance(manifest, dict) and isinstance(manifest.get("evals"), dict):
        declared = manifest["evals"].get("scorecard_path")
    candidates = []
    if isinstance(declared, str):
        candidates.append(folder / Path(declared).with_suffix(".json"))
    for sub in ("reports", "out"):
        candidates += sorted((folder / sub).glob("*scorecard*.json")) if (folder / sub).is_dir() else []
    seen = set()
    for c in candidates:
        if c in seen or not c.is_file():
            continue
        seen.add(c)
        data = _json(c)
        base = _normalise(data.get("baseline")) if isinstance(data, dict) else None
        if base:
            live = _normalise(data.get("live"))
            return {"source": c.relative_to(folder).as_posix(), "kind": "json", "baseline": base, "live_in_file": live, "note": ""}
    if isinstance(declared, str) and (folder / declared).is_file() and declared.endswith(".md"):
        try:
            parsed = parse_scorecard_md((folder / declared).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            parsed = None
        if parsed:
            return {"source": declared, "kind": "markdown", "baseline": parsed, "live_in_file": None,
                    "note": "read from the markdown table, which carries no copy of the declared bar"}
    return {"source": None, "kind": "none", "baseline": None, "live_in_file": None,
            "note": f"no scorecard found at {declared or 'the declared path'}"}


def find_live(folder):
    """Live evidence: {'results_dir', 'scorecard', 'config_present', 'model_configured', 'run_switch', 'caps', 'run_record'}.

    run_record is true when recording.jsonl is not empty and run_summary.json says the run completed with at least one call.
    """
    folder = Path(folder)
    cfg = _yaml(folder / "live" / "live_config.yaml")
    cfg = cfg if isinstance(cfg, dict) else {}
    req = _yaml(folder / "live" / "run_request.yaml")
    req = req if isinstance(req, dict) else {}
    model = cfg.get("model")
    caps = {"max_calls": cfg.get("max_calls"), "max_output_tokens_per_run": cfg.get("max_output_tokens_per_run")}
    if caps["max_output_tokens_per_run"] is None and isinstance(cfg.get("max_output_tokens"), int) and isinstance(cfg.get("max_calls"), int):
        caps["max_output_tokens_per_run"] = cfg["max_output_tokens"] * cfg["max_calls"]
    sc_path = folder / "live" / "results" / "scorecard.json"
    sc = _normalise(_json(sc_path)) if sc_path.is_file() else None
    rec = folder / "live" / "results" / "recording.jsonl"
    summary = _json(folder / "live" / "results" / "run_summary.json")
    run_record = bool(rec.is_file() and rec.stat().st_size > 0 and isinstance(summary, dict) and summary.get("stop_reason") == "completed" and (summary.get("calls") or 0) > 0)
    return {"results_dir": (folder / "live" / "results").is_dir(), "scorecard": sc, "config_present": bool(cfg),
            "model_configured": isinstance(model, str) and bool(model.strip()), "run_switch": bool(req.get("run")), "caps": caps, "run_record": run_record}


# ---- audit logs and queues ------------------------------------------------------------------------------------

def find_audit_logs(folder):
    """Every JSON Lines file under out/ whose path contains 'audit'. Each: path, entries, chained, ok, reason, events."""
    folder = Path(folder)
    logs = []
    out = folder / "out"
    for p in sorted(out.rglob("*.jsonl")) if out.is_dir() else []:
        if "audit" not in p.relative_to(out).as_posix():
            continue
        rows, bad = [], 0
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            logs.append({"path": p.relative_to(folder).as_posix(), "entries": 0, "chained": False, "ok": False, "reason": "unreadable", "events": {}})
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if isinstance(row, dict):
                rows.append(row)
            else:
                bad += 1
        chained = bool(rows) and all("hash" in r and "prev" in r for r in rows)
        if bad:
            ok, reason = False, f"{bad} line(s) are not JSON"
        elif chained:
            v = verify_audit(p)
            ok, reason = v.ok, v.reason
        else:
            ok, reason = True, "no hash chain in this log"
        logs.append({"path": p.relative_to(folder).as_posix(), "entries": len(rows), "chained": chained, "ok": ok, "reason": reason,
                     "events": dict(sorted(Counter(str(r.get("event")) for r in rows).items()))})
    return logs


def find_queue(folder):
    """Proposals from approval queue files under out/. Returns (proposals, unreadable_count)."""
    folder = Path(folder)
    out = folder / "out"
    props, bad = [], 0

    def keep(d, where):
        if isinstance(d, dict) and all(k in d for k in QUEUE_KEYS):
            props.append({"id": d["id"], "status": d["status"], "action": d["action"], "decided_by": d.get("decided_by"),
                          "edited": bool(d.get("edits")), "where": where})
            return True
        return False

    for p in sorted(out.rglob("*.json")) if out.is_dir() else []:
        if not ID_FILE.match(p.name):
            continue
        d = _json(p)
        if not keep(d, p.parent.relative_to(folder).as_posix()):
            bad += 1
    for p in sorted(out.rglob("proposals.jsonl")) if out.is_dir() else []:
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            bad += 1
            continue
        for line in lines:
            if line.strip():
                try:
                    d = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                if not keep(d, p.relative_to(folder).as_posix()):
                    bad += 1
    return props, bad


def find_model_calls(folder):
    """(calls, source file) from the first run summary under out/ or reports/ that has a model_calls number, else (None, None)."""
    folder = Path(folder)

    def search(obj, key, depth=0):
        if isinstance(obj, dict):
            if isinstance(obj.get(key), int) and not isinstance(obj.get(key), bool):
                return obj[key]
            if depth < 3:
                for v in obj.values():
                    r = search(v, key, depth + 1)
                    if r is not None:
                        return r
        return None

    for sub in ("out", "reports"):
        d = folder / sub
        for p in sorted(d.glob("*.json")) if d.is_dir() else []:
            data = _json(p)
            n = search(data, "model_calls")
            if n is None and p.name == "budget.json" and isinstance(data, dict) and isinstance(data.get("calls"), int):
                n = data["calls"]
            if n is not None:
                return n, p.relative_to(folder).as_posix()
    return None, None


def find_last_run(folder):
    """(date text, source) from the run's config: as_of in config.yaml, else facts_as_of in the live config."""
    folder = Path(folder)
    cfg = _yaml(folder / "config.yaml")
    if isinstance(cfg, dict) and cfg.get("as_of") is not None:
        return str(cfg["as_of"]), "config.yaml as_of"
    live = _yaml(folder / "live" / "live_config.yaml")
    if isinstance(live, dict) and live.get("facts_as_of") is not None:
        return str(live["facts_as_of"]), "live/live_config.yaml facts_as_of"
    return None, None


def prompt_files(folder):
    d = Path(folder) / "prompts"
    return sorted(p.name for p in d.iterdir() if p.is_file() and p.suffix in (".txt", ".md") and p.name.lower() != "readme.md") if d.is_dir() else []


def collect(folder, policy):
    """Everything the gate, the registry and the reports need about one agent."""
    folder = Path(folder)
    manifest, problems = load_agent_manifest(folder)
    raw = manifest or raw_manifest(folder)
    cases_dir = None
    ev = raw.get("evals") if isinstance(raw.get("evals"), dict) else {}
    if isinstance(ev.get("cases_path"), str) and "/" in ev["cases_path"]:
        cases_dir = ev["cases_path"].split("/")[0]
    calls, calls_src = find_model_calls(folder)
    last, last_src = find_last_run(folder)
    props, bad_props = find_queue(folder)
    return {
        "name": raw.get("name") if isinstance(raw.get("name"), str) else folder.name,
        "folder": folder.name,
        "path": folder,
        "manifest": manifest,
        "raw": raw,
        "problems": problems,
        "scorecard": find_scorecard(folder, raw),
        "live": find_live(folder),
        "audit_logs": find_audit_logs(folder),
        "queue": props,
        "queue_unreadable": bad_props,
        "model_calls": calls, "model_calls_source": calls_src,
        "last_run": last, "last_run_source": last_src,
        "prompts": prompt_files(folder),
        "scan": scan_agent(folder, policy, extra_folders=[cases_dir] if cases_dir else []),
        "cases_dir": cases_dir,
        "has_answer_dir": (folder / "answer").is_dir(),
    }
