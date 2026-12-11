"""The plan as config: versions with effective dates."""
from datetime import date

from .common import InputError, convert, load_yaml, parse_date


class Plan:
    def __init__(self, data):
        weights = convert(data.get("quarter_weights", []))
        if len(weights) != 4:
            raise InputError("plan.yaml: quarter_weights needs exactly four values.")
        self.quarter_weights = weights
        raw = data.get("versions") or []
        if not raw:
            raise InputError("plan.yaml: no versions.")
        self.versions = []
        for v in raw:
            v = convert(v)
            v["effective_from"] = v["effective_from"] if isinstance(v["effective_from"], date) else parse_date(v["effective_from"])
            self.versions.append(v)
        self.versions.sort(key=lambda v: v["effective_from"])
        ids = [v["id"] for v in self.versions]
        if len(set(ids)) != len(ids):
            raise InputError("plan.yaml: duplicate version ids.")

    def at(self, d):
        """The version in force on date d, or None."""
        found = None
        for v in self.versions:
            if v["effective_from"] <= d:
                found = v
        return found


def load_plan(build):
    return Plan(load_yaml(build / "plan.yaml"))
