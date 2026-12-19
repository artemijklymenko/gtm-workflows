"""Loader and validator for `agent.yaml`, the declaration every agent build carries.

    name, purpose, owner_role, status, model_steps, tools, data_read, data_never_read, budget, evals, risk_tier

Rules enforced here, because the registry relies on them:
* every write tool has approval `required` or `auto-logged`
* a high risk tier needs approval `required` on every write tool
* a low risk tier has no write tools
* an eval case file, a pass bar and a scorecard path are present
* the budget (calls and output tokens per run) is set
* a path is never both read and never-read

Protects against: an agent that declares less than it does being accepted without a human noticing.
Does not protect against: an agent that does more than it declares. The declaration is checked against the code by
review and by the registry, not by this file.
"""
from pathlib import Path

import yaml

STATUSES = ("shadow", "assisted", "live-with-approval")
RISK_TIERS = ("low", "medium", "high")
TOOL_KINDS = ("read", "write")
APPROVALS = ("none", "required", "auto-logged")
TOP_KEYS = ("name", "purpose", "owner_role", "status", "model_steps", "tools", "data_read", "data_never_read", "budget", "evals", "risk_tier")


class ManifestError(Exception):
    """The manifest is invalid. `problems` lists every problem found."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def _text(d, key, where, problems):
    v = d.get(key)
    if not isinstance(v, str) or not v.strip():
        problems.append(f"{where}: {key} must be a non-empty string")
        return False
    return True


def validate_manifest(m, base_dir=None):
    """Return a list of problems (empty when valid). With `base_dir`, also check that cases_path exists."""
    p = []
    if not isinstance(m, dict):
        return ["manifest must be a mapping"]
    for key in TOP_KEYS:
        if key not in m:
            p.append(f"missing {key}")
    for key in ("name", "purpose", "owner_role"):
        if key in m:
            _text(m, key, "manifest", p)
    if isinstance(m.get("purpose"), str) and m["purpose"].count(". ") > 0:
        p.append("purpose must be one sentence")
    if "status" in m and m["status"] not in STATUSES:
        p.append(f"status must be one of {STATUSES}")
    if "risk_tier" in m and m["risk_tier"] not in RISK_TIERS:
        p.append(f"risk_tier must be one of {RISK_TIERS}")

    steps = m.get("model_steps")
    if "model_steps" in m:
        if not isinstance(steps, list) or not steps:
            p.append("model_steps must be a non-empty list")
        else:
            names = []
            for i, s in enumerate(steps):
                where = f"model_steps[{i}]"
                if not isinstance(s, dict):
                    p.append(f"{where} must be a mapping")
                    continue
                for key in ("step", "what_it_decides", "schema_ref", "baseline"):
                    _text(s, key, where, p)
                names.append(s.get("step"))
            if len(set(names)) != len(names):
                p.append("model_steps has a duplicate step name")

    tools = m.get("tools")
    writes = []
    if "tools" in m:
        if not isinstance(tools, list):
            p.append("tools must be a list")
        else:
            names = []
            for i, t in enumerate(tools):
                where = f"tools[{i}]"
                if not isinstance(t, dict):
                    p.append(f"{where} must be a mapping")
                    continue
                for key in ("name", "target"):
                    _text(t, key, where, p)
                names.append(t.get("name"))
                label = t.get("name") or where
                if t.get("kind") not in TOOL_KINDS:
                    p.append(f"tool {label}: kind must be one of {TOOL_KINDS}")
                if t.get("approval") not in APPROVALS:
                    p.append(f"tool {label}: approval must be one of {APPROVALS}")
                if t.get("kind") == "write":
                    writes.append(t)
                    if t.get("approval") not in ("required", "auto-logged"):
                        p.append(f"tool {label}: a write tool needs approval 'required' or 'auto-logged'")
                    if m.get("risk_tier") == "high" and t.get("approval") != "required":
                        p.append(f"tool {label}: a high risk agent needs approval 'required' on every write tool")
            if len(set(names)) != len(names):
                p.append("tools has a duplicate tool name")
    if m.get("risk_tier") == "low" and writes:
        p.append("risk_tier low means read only, but the agent has write tools")

    for key in ("data_read", "data_never_read"):
        if key in m and (not isinstance(m[key], list) or not all(isinstance(x, str) and x.strip() for x in m[key])):
            p.append(f"{key} must be a list of paths")
    if isinstance(m.get("data_read"), list) and isinstance(m.get("data_never_read"), list):
        both = sorted(set(map(str, m["data_read"])) & set(map(str, m["data_never_read"])))
        if both:
            p.append(f"paths in both data_read and data_never_read: {both}")

    b = m.get("budget")
    if "budget" in m:
        if not isinstance(b, dict):
            p.append("budget must be a mapping")
        else:
            for key in ("max_calls_per_run", "max_output_tokens_per_run"):
                v = b.get(key)
                if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
                    p.append(f"budget.{key} must be a positive integer")

    ev = m.get("evals")
    if "evals" in m:
        if not isinstance(ev, dict):
            p.append("evals must be a mapping")
        else:
            _text(ev, "cases_path", "evals", p)
            _text(ev, "scorecard_path", "evals", p)
            bar = ev.get("pass_bar")
            if not isinstance(bar, dict) or not bar:
                p.append("evals.pass_bar must be a non-empty mapping")
            elif not isinstance(bar.get("overall"), (int, float)) or isinstance(bar.get("overall"), bool) or not 0 < bar["overall"] <= 1:
                p.append("evals.pass_bar.overall must be a number above 0 and at most 1")
            if base_dir is not None and isinstance(ev.get("cases_path"), str) and not (Path(base_dir) / ev["cases_path"]).is_file():
                p.append(f"evals.cases_path not found: {ev['cases_path']}")
    return p


def load_manifest(path):
    """Read and validate an agent.yaml. Raises ManifestError listing every problem. Returns the dict."""
    path = Path(path)
    if not path.is_file():
        raise ManifestError([f"manifest not found: {path}"])
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        raise ManifestError([f"{path.name} is not valid YAML: {str(e)[:120]}"])
    problems = validate_manifest(data, base_dir=path.parent)
    if problems:
        raise ManifestError(problems)
    return data
