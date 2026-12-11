"""Eval harness: cases in YAML, graders, scorecards.

A case is {id, step, input, expect, tags?}. `expect` is a dict (or a list of dicts) with a `grader` key. A case
passes when every check passes. `run_step(step, input)` is the build's function, so the same cases score the
baseline and the live model through the same door.

    - id: c1
      step: classify
      input: {message: "..."}
      expect: {grader: exact, field: label, value: billing}
      tags: [easy]

Protects against: shipping a change that makes the agent worse without anyone seeing it, and against a pass bar
moved after the results are in (the bar is an argument to `scorecard` and is stored in the result).
Does not protect against: eval cases that are too easy or that the prompt was written to fit. A pass is only
as good as the cases.
"""
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .guard import grounded
from .model import RunStopped, scrub


class EvalError(Exception):
    """Cases, graders or the pass bar are malformed."""


@dataclass
class GradeResult:
    passed: bool
    score: float
    detail: str = ""


@dataclass
class EvalResult:
    case_id: str
    step: str
    tags: list
    passed: bool
    score: float
    details: list = field(default_factory=list)
    error: str = ""


# ---- cases ---------------------------------------------------------------------------------------------------------

def load_cases(path):
    """Read cases from a YAML file (a list, or a mapping with a `cases` list) and validate them."""
    p = Path(path)
    if not p.is_file():
        raise EvalError(f"eval cases not found: {p}")
    try:
        data = yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        raise EvalError(f"{p.name} is not valid YAML: {str(e)[:120]}")
    if isinstance(data, dict):
        data = data.get("cases")
    return validate_cases(data)


def validate_cases(cases):
    if not isinstance(cases, list) or not cases:
        raise EvalError("eval cases must be a non-empty list")
    seen = set()
    for i, c in enumerate(cases):
        if not isinstance(c, dict):
            raise EvalError(f"case {i + 1} is not a mapping")
        cid = c.get("id")
        for key in ("id", "step", "input", "expect"):
            if key not in c or c[key] in (None, ""):
                raise EvalError(f"case {cid or i + 1} is missing {key!r}")
        if cid in seen:
            raise EvalError(f"duplicate case id {cid!r}")
        seen.add(cid)
        if not isinstance(c.get("tags", []), list):
            raise EvalError(f"case {cid}: tags must be a list")
        for chk in _checks(c["expect"], cid):
            if not isinstance(chk.get("grader"), str):
                raise EvalError(f"case {cid}: every expect needs a grader name")
    return cases


def _checks(expect, cid="?"):
    if isinstance(expect, dict):
        return [expect]
    if isinstance(expect, list) and expect and all(isinstance(x, dict) for x in expect):
        return expect
    raise EvalError(f"case {cid}: expect must be a mapping or a list of mappings")


# ---- graders -------------------------------------------------------------------------------------------------------

_MISSING = object()


def pick(output, path):
    """Dotted-path lookup into dicts and lists ('items.0.label'). Returns _MISSING when absent."""
    cur = output
    for part in str(path).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return _MISSING
    return cur


def _norm(x):
    return re.sub(r"\s+", " ", x).strip().casefold() if isinstance(x, str) else x


def _as_list(x):
    return list(x) if isinstance(x, (list, tuple, set)) else [x]


def g_exact(out, ex, case):
    return GradeResult(out == ex.get("value"), 1.0 if out == ex.get("value") else 0.0, f"got {out!r}, wanted {ex.get('value')!r}")


def g_one_of(out, ex, case):
    ok = out in _as_list(ex.get("values"))
    return GradeResult(ok, 1.0 if ok else 0.0, f"got {out!r}, allowed {ex.get('values')!r}")


def g_set_f1(out, ex, case):
    got, want = {_norm(x) for x in _as_list(out) if x is not None}, {_norm(x) for x in _as_list(ex.get("value", [])) if x is not None}
    tp = len(got & want)
    p = tp / len(got) if got else (1.0 if not want else 0.0)
    r = tp / len(want) if want else (1.0 if not got else 0.0)
    f1 = 1.0 if not got and not want else (2 * p * r / (p + r) if p + r else 0.0)
    bar = float(ex.get("min_f1", 1.0))
    return GradeResult(f1 >= bar, round(f1, 4), f"f1 {f1:.2f} (bar {bar}); missing {sorted(map(str, want - got))}, extra {sorted(map(str, got - want))}")


def g_numeric_within(out, ex, case):
    if isinstance(out, bool) or not isinstance(out, (int, float)) or not math.isfinite(out):
        return GradeResult(False, 0.0, f"not a number: {out!r}")
    want, tol = float(ex["value"]), float(ex.get("tolerance", 0))
    if "relative" in ex:
        tol = max(tol, abs(want) * float(ex["relative"]))
    ok = abs(out - want) <= tol
    return GradeResult(ok, 1.0 if ok else 0.0, f"got {out}, wanted {want} within {tol}")


def _haystack(out):
    return [_norm(x) for x in out] if isinstance(out, list) else _norm(out if isinstance(out, str) else json.dumps(out, sort_keys=True))


def _contains(hay, needle):
    return needle in hay if isinstance(hay, list) else needle in hay


def g_contains_all(out, ex, case):
    hay = _haystack(out)
    missing = [v for v in _as_list(ex.get("values")) if not _contains(hay, _norm(v))]
    return GradeResult(not missing, 1.0 if not missing else 0.0, f"missing {missing}")


def g_contains_none(out, ex, case):
    hay = _haystack(out)
    found = [v for v in _as_list(ex.get("values")) if _contains(hay, _norm(v))]
    return GradeResult(not found, 1.0 if not found else 0.0, f"found {found}")


def g_grounded_quotes(out, ex, case):
    source = ex.get("source")
    if source is None and ex.get("source_from_input"):
        source = pick(case.get("input"), ex["source_from_input"])
    if not isinstance(source, str):
        raise EvalError(f"case {case.get('id')}: grounded_quotes needs `source` or `source_from_input` that points to text")
    quotes = [q.get("quote") if isinstance(q, dict) else q for q in _as_list(out) if q is not None]
    bad = [q for q in quotes if not grounded(q, source)]
    enough = len(quotes) >= int(ex.get("min_quotes", 1))
    ok = enough and not bad
    return GradeResult(ok, 1.0 if ok else 0.0, f"{len(quotes)} quotes, ungrounded {bad}" if enough else f"only {len(quotes)} quotes")


BUILTIN_GRADERS = {"exact": g_exact, "one_of": g_one_of, "set_f1": g_set_f1, "numeric_within": g_numeric_within,
                   "contains_all": g_contains_all, "contains_none": g_contains_none, "grounded_quotes": g_grounded_quotes}


def _to_grade(x):
    if isinstance(x, GradeResult):
        return x
    if isinstance(x, tuple):
        return GradeResult(bool(x[0]), 1.0 if x[0] else 0.0, str(x[1]) if len(x) > 1 else "")
    return GradeResult(bool(x), 1.0 if x else 0.0, "")


def run_evals(cases, run_step, graders=None):
    """Run every case. `graders` adds named functions (output, expect, case) -> GradeResult | bool | (bool, detail).

    A step that raises is a failed case, not a crash. A RunStopped (cap reached, auth) is re-raised: the run is over.
    The `custom` grader calls graders[expect['name']].
    """
    table = {**BUILTIN_GRADERS, **(graders or {})}
    results = []
    for case in validate_cases(cases):
        cid, step, tags = case["id"], case["step"], list(case.get("tags", []))
        try:
            output = run_step(step, case["input"])
        except RunStopped:
            raise
        except Exception as exc:                      # noqa: BLE001  the build's step is not trusted to be clean
            results.append(EvalResult(cid, step, tags, False, 0.0, [], scrub(f"{type(exc).__name__}: {exc}")[:200]))
            continue
        grades = []
        for chk in _checks(case["expect"], cid):
            name = chk["grader"]
            fn = table.get(chk["name"]) if name == "custom" else table.get(name)
            if fn is None:
                raise EvalError(f"case {cid}: unknown grader {chk.get('name') if name == 'custom' else name!r}")
            value = output
            if "field" in chk:
                value = pick(output, chk["field"])
                if value is _MISSING:
                    grades.append(GradeResult(False, 0.0, f"field {chk['field']!r} missing from output"))
                    continue
            grades.append(_to_grade(fn(value, chk, case)))
        results.append(EvalResult(cid, step, tags, all(g.passed for g in grades), round(sum(g.score for g in grades) / len(grades), 4),
                                  [g.detail for g in grades]))
    return results


# ---- scorecard -----------------------------------------------------------------------------------------------------

def _rate(group):
    n = len(group)
    k = sum(1 for r in group if r.passed)
    return {"n": n, "passed": k, "pass_rate": round(k / n, 4) if n else 0.0}


def scorecard(results, pass_bar):
    """Totals by step and tag, and pass or fail against `pass_bar`.

    pass_bar: {"overall": 0.9, "by_step": {"classify": 0.85}, "by_tag": {"adversarial": 1.0}}. Declare it before the run.
    A named step or tag with no cases fails its check.
    """
    if not isinstance(pass_bar, dict) or "overall" not in pass_bar:
        raise EvalError("pass_bar must be a dict with at least an 'overall' rate")
    steps, tags = {}, {}
    for r in results:
        steps.setdefault(r.step, []).append(r)
        for t in r.tags:
            tags.setdefault(t, []).append(r)
    checks = []

    def check(name, bar, group):
        actual = _rate(group)["pass_rate"] if group else None
        checks.append({"name": name, "bar": bar, "actual": actual, "ok": actual is not None and actual >= bar})
    check("overall", pass_bar["overall"], list(results))
    for s in sorted(pass_bar.get("by_step", {})):
        check(f"step:{s}", pass_bar["by_step"][s], steps.get(s, []))
    for t in sorted(pass_bar.get("by_tag", {})):
        check(f"tag:{t}", pass_bar["by_tag"][t], tags.get(t, []))
    overall = _rate(results)
    return {"total": overall["n"], "passed": overall["passed"], "pass_rate": overall["pass_rate"],
            "errors": sum(1 for r in results if r.error),
            "mean_score": round(sum(r.score for r in results) / len(results), 4) if results else 0.0,
            "by_step": {s: _rate(steps[s]) for s in sorted(steps)}, "by_tag": {t: _rate(tags[t]) for t in sorted(tags)},
            "failed_cases": [r.case_id for r in results if not r.passed], "pass_bar": pass_bar, "checks": checks,
            "verdict": "pass" if results and all(c["ok"] for c in checks) else "fail"}


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def render_scorecard_md(sc, title="Scorecard"):
    """A markdown table for one scorecard."""
    out = [f"# {title}", "", f"Verdict against the declared bar: **{sc['verdict']}**. {sc['passed']} of {sc['total']} cases passed ({_pct(sc['pass_rate'])}).", "",
           "| Check | Bar | Result | Met |", "| --- | --- | --- | --- |"]
    out += [f"| {c['name']} | {_pct(c['bar'])} | {_pct(c['actual'])} | {'yes' if c['ok'] else 'no'} |" for c in sc["checks"]]
    out += ["", "| Step | Cases | Passed | Rate |", "| --- | --- | --- | --- |"]
    out += [f"| {s} | {v['n']} | {v['passed']} | {_pct(v['pass_rate'])} |" for s, v in sc["by_step"].items()]
    if sc["by_tag"]:
        out += ["", "| Tag | Cases | Passed | Rate |", "| --- | --- | --- | --- |"]
        out += [f"| {t} | {v['n']} | {v['passed']} | {_pct(v['pass_rate'])} |" for t, v in sc["by_tag"].items()]
    if sc["failed_cases"]:
        out += ["", "Failed cases: " + ", ".join(sc["failed_cases"]) + "."]
    return "\n".join(out) + "\n"


def write_scorecard(md_path, json_path, baseline, live=None, title="Scorecard"):
    """Write the markdown and JSON scorecard. With a recorded live scorecard it adds a side-by-side table.

    Without one it says so in one line and shows the baseline alone.
    """
    md = render_scorecard_md(baseline, f"{title}: baseline")
    if live is None:
        md += "\nNo live run has been recorded, so only the baseline is scored.\n"
    else:
        md += "\n" + render_scorecard_md(live, f"{title}: live model").split("\n", 1)[1]
        md += "\n## Side by side\n\n| Group | Baseline | Live model |\n| --- | --- | --- |\n"
        md += f"| overall | {_pct(baseline['pass_rate'])} ({baseline['passed']}/{baseline['total']}) | {_pct(live['pass_rate'])} ({live['passed']}/{live['total']}) |\n"
        for s in sorted(set(baseline["by_step"]) | set(live["by_step"])):
            b, v = baseline["by_step"].get(s), live["by_step"].get(s)
            md += f"| step {s} | {_pct(b['pass_rate']) if b else 'n/a'} | {_pct(v['pass_rate']) if v else 'n/a'} |\n"
        for t in sorted(set(baseline["by_tag"]) | set(live["by_tag"])):
            b, v = baseline["by_tag"].get(t), live["by_tag"].get(t)
            md += f"| tag {t} | {_pct(b['pass_rate']) if b else 'n/a'} | {_pct(v['pass_rate']) if v else 'n/a'} |\n"
        md += f"| verdict | {baseline['verdict']} | {live['verdict']} |\n"
    Path(md_path).parent.mkdir(parents=True, exist_ok=True)
    Path(md_path).write_text(md)
    Path(json_path).parent.mkdir(parents=True, exist_ok=True)
    Path(json_path).write_text(json.dumps({"baseline": baseline, "live": live}, sort_keys=True, indent=2) + "\n")


def load_recorded_live(build_dir):
    """The scorecard dict from <build>/live/results/scorecard.json, or None when no live run was recorded."""
    p = Path(build_dir) / "live" / "results" / "scorecard.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text())
    except ValueError:
        return None
    return data if isinstance(data, dict) and "checks" in data else None
