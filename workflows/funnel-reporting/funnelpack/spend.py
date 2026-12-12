"""Monthly channel spend: read, check, and say which source-months can be trusted."""
import csv
import datetime as dt
from pathlib import Path

from . import cal
from .load import InputError, Quarantined


class SpendTable:
    def __init__(self, clean, problems, quarantined, sources, months):
        self.clean = clean              # {(source, month): eur}
        self.problems = problems        # [(source, month, reason)] for source-months that cannot be used
        self.quarantined = quarantined
        self.sources = sources
        self.months = months

    def usable(self, source, month):
        return (source, month) in self.clean

    def amount(self, source, month):
        return self.clean[(source, month)]

    def unusable_months(self, source):
        return sorted(m for (s, m, _) in self.problems if s == source)


def load_spend(path, cfg):
    """Return a SpendTable. Raises InputError when the file is absent, empty or lacks columns."""
    path = Path(path)
    if not path.is_file():
        raise InputError("Spend file not found: %s." % path.name)
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        missing = [c for c in ("month", "source", "spend_eur") if c not in header]
        if missing:
            raise InputError("Spend file %s is missing column(s): %s." % (path.name, ", ".join(missing)))
        rows = list(enumerate(reader, start=2))
    if not rows:
        raise InputError("Spend file %s has a header and no rows." % path.name)
    sources = cfg["population"]["new_business_sources"]
    months = cal.months_between(cfg["window_start"], cfg["window_end"])
    bad, groups = [], {}
    for n, r in rows:
        key = "%s %s" % (r.get("source", ""), r.get("month", ""))

        def reject(reason):
            bad.append(Quarantined("channel_spend_monthly.csv", n, key, reason))

        try:
            m = dt.date.fromisoformat((r["month"] or "").strip())
        except ValueError:
            reject("month is not a date")
            continue
        if m.day != 1 or m not in months:
            reject("month is not a first-of-month inside the window")
            continue
        if r["source"] not in sources:
            reject("unknown source '%s'" % r["source"])
            continue
        try:
            v = float(r["spend_eur"])
        except (ValueError, TypeError):
            reject("spend_eur is not a number")
            groups.setdefault((r["source"], m), []).append("not a number")
            continue
        if v < 0:
            reject("spend_eur is negative")
            groups.setdefault((r["source"], m), []).append("negative")
            continue
        groups.setdefault((r["source"], m), []).append(v)
    clean, problems, repeats = {}, [], []
    for s in sources:
        for m in months:
            vals = groups.get((s, m), [])
            if not vals:
                problems.append((s, m, "no spend row"))
            elif any(isinstance(v, str) for v in vals):
                problems.append((s, m, "the spend row is %s" % next(v for v in vals if isinstance(v, str))))
            elif len(set(vals)) > 1:
                problems.append((s, m, "repeated with different values"))
                for n, r in rows:
                    if r["source"] == s and (r["month"] or "").strip() == m.isoformat():
                        bad.append(Quarantined("channel_spend_monthly.csv", n, "%s %s" % (s, m.isoformat()),
                                               "repeated with different values, month dropped"))
            else:
                clean[(s, m)] = vals[0]
                if len(vals) > 1:
                    repeats.append((s, m, len(vals)))
    problems.sort(key=lambda p: (p[0], p[1]))
    bad.sort(key=lambda q: (q.row, q.reason))
    t = SpendTable(clean, problems, bad, sources, months)
    t.exact_repeats = repeats
    return t
