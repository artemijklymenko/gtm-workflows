"""Each figure in the pack is registered once under an id. A repeat must carry the same value."""
import json


class ConsistencyError(Exception):
    """Two tables disagree, or a total does not add up. The message names the failing check."""


class Facts:
    def __init__(self):
        self.raw = {}
        self.text = {}
        self.uses = []

    def show(self, fid, raw, fmt, section):
        """Register a figure and return its text. The same id with a different raw value is an error."""
        if fid in self.raw and self.raw[fid] != raw:
            raise ConsistencyError("Figure '%s' has two values: %r and %r (second use in %s)." % (fid, self.raw[fid], raw, section))
        text = fmt(raw)
        self.raw[fid] = raw
        self.text[fid] = text
        self.uses.append((fid, section))
        return text

    def listing(self):
        out = {}
        for fid, section in self.uses:
            e = out.setdefault(fid, {"id": fid, "text": self.text[fid], "sections": []})
            if section not in e["sections"]:
                e["sections"].append(section)
        return [out[k] for k in sorted(out)]

    def to_json(self):
        return json.dumps(self.listing(), indent=1, sort_keys=True) + "\n"


def pct1(x):
    return "n/a" if x is None else "%.1f%%" % (100 * x)


def pct0(x):
    return "n/a" if x is None else "%.0f%%" % (100 * x)


def num(x):
    return "{:,}".format(int(round(x)))


def eur(x):
    return "n/a" if x is None else "EUR " + "{:,}".format(int(round(x)))


def days(x):
    return "n/a" if x is None else "%.0f days" % x


def ratio(x):
    return "n/a" if x is None else "%.1fx" % x


def months_(x):
    return "n/a" if x is None else "%.1f months" % x


def eur_day(x):
    return "n/a" if x is None else "EUR %s per day" % "{:,}".format(int(round(x)))
