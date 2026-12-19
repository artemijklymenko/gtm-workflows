"""Load metrics.yaml, check it against the code, and render METRIC_DICTIONARY.md."""
import inspect

import yaml

from . import metrics as metric_functions
from .config import BUILD_DIR

FIELDS = ["name", "title", "function", "unit", "definition", "population", "anchor", "excludes", "owner"]


def load_dictionary(path=None):
    with open(path or BUILD_DIR / "metrics.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)["metrics"]


def check(entries):
    """Return a list of problems between the dictionary and the code. Empty means they agree."""
    problems, names = [], set()
    for e in entries:
        for f in FIELDS:
            if not e.get(f):
                problems.append("%s: field '%s' is empty" % (e.get("name", "?"), f))
        if e["name"] in names:
            problems.append("%s appears twice" % e["name"])
        names.add(e["name"])
        fn = getattr(metric_functions, e["function"], None)
        if not callable(fn):
            problems.append("%s: no function '%s' in metrics.py" % (e["name"], e["function"]))
    public = {n for n, f in inspect.getmembers(metric_functions, inspect.isfunction)
              if f.__module__ == metric_functions.__name__ and not n.startswith("_")}
    registered = {e["function"] for e in entries}
    # quarterly_quota is a helper of pipeline_coverage and has no entry of its own
    for n in sorted(public - registered - {"quarterly_quota"}):
        problems.append("function '%s' has no entry in metrics.yaml" % n)
    return problems


def render(entries, used=None):
    lines = ["# Metric dictionary", "",
             "Every figure in the weekly pack is produced by one function named here. Each metric has exactly one definition. "
             "Win rate exists in two named forms, by count and by value, and neither is ever called just \"win rate\". "
             "This file is generated from `metrics.yaml`.", ""]
    for e in entries:
        lines += ["## %s (`%s`)" % (e["title"], e["name"]), "",
                  "| | |", "|---|---|",
                  "| Definition | %s |" % e["definition"],
                  "| Population | %s |" % e["population"],
                  "| Anchored on | %s |" % e["anchor"],
                  "| Left out, and why | %s |" % e["excludes"],
                  "| Unit | %s |" % e["unit"],
                  "| Owner | %s |" % e["owner"],
                  "| Function | `funnelpack.metrics.%s` |" % e["function"], ""]
    return "\n".join(lines)
