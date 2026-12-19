"""The rule catalogue (rules.yaml) and its checks."""
import yaml

from .config import BUILD, InputError

REQUIRED = ["id", "object", "description", "severity", "owner_role", "breaks", "auto_fix", "fix", "prevention", "counts_in_score"]
SEVERITIES = ("critical", "high", "medium", "low")
OWNER_ROLES = ("AE", "Sales Manager", "SDR", "RevOps")
OBJECTS = ("account", "contact", "deal", "enrolment")
KNOWN_BUILDS = ("forecast-and-pipeline", "quote-approval-routing", "deal-to-invoice", "segment-coverage", "buying-signal-routing",
                "ai-account-scoring", "customer-health-and-solution-priority", "this build")


def load_rules(path=None):
    path = path or BUILD / "rules.yaml"
    try:
        data = yaml.safe_load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        raise InputError(f"Rule catalogue not found: {path}")
    rules = data["rules"]
    problems = check_rules(rules)
    if problems:
        raise InputError("Rule catalogue problems: " + "; ".join(problems))
    return {r["id"]: r for r in rules}


def check_rules(rules):
    out, seen = [], set()
    for r in rules:
        rid = r.get("id", "?")
        for f in REQUIRED:
            if f not in r or r[f] in (None, ""):
                out.append(f"{rid}: missing {f}")
        if rid in seen:
            out.append(f"{rid}: duplicate id")
        seen.add(rid)
        if r.get("severity") not in SEVERITIES:
            out.append(f"{rid}: bad severity")
        if r.get("owner_role") not in OWNER_ROLES:
            out.append(f"{rid}: bad owner_role")
        if r.get("object") not in OBJECTS:
            out.append(f"{rid}: bad object")
        for b in r.get("breaks") or []:
            if b.get("build") not in KNOWN_BUILDS:
                out.append(f"{rid}: unknown build {b.get('build')}")
            if not b.get("effect"):
                out.append(f"{rid}: break without effect")
        if r.get("auto_fix") not in (True, False):
            out.append(f"{rid}: auto_fix must be true or false")
    return out
