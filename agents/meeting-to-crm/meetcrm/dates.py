"""Date reading for English notes. Every relative date is resolved against the meeting date, never the run date.

Conventions (set in config.yaml, fixed here):
* "next Thursday", "on Friday", "this Friday": the first such weekday strictly after the meeting date.
* "end of the month": the last day of the meeting month. "end of next month": the last day of the month after.
* "in February" with no day: the last day of February, kind `month_only`, which the caller treats as implied.
* A date with no year is the first such date after the meeting date.
"""
import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
WEEKDAYS = {d.lower(): i for i, d in enumerate(calendar.day_name)}
WEEKDAYS.update({"tue": 1, "wed": 2, "thu": 3, "thur": 3, "fri": 4})   # "mon", "sat" and "sun" are ordinary words too
NUMBER_WORDS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10, "twelve": 12}

_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_WD = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_NUM = r"\d{1,2}|" + "|".join(NUMBER_WORDS)

PATTERNS = [
    ("explicit", re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")),
    ("dmy", re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MON})\b\.?(?:,?\s+(\d{{4}}))?", re.I)),
    ("mdy", re.compile(rf"\b({_MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*(?:seats|users|%))(?:,?\s+(\d{{4}}))?", re.I)),
    ("end_next_month", re.compile(r"\bend of next month\b", re.I)),
    ("end_month", re.compile(r"\b(?:end of (?:the|this) month|month[- ]end)\b", re.I)),
    ("end_of_month_name", re.compile(rf"\b(?:end of|late)\s+({_MON})\b(?:\s+(\d{{4}}))?", re.I)),
    ("tomorrow", re.compile(r"\btomorrow\b", re.I)),
    ("in_n", re.compile(rf"\bin (?:about |around |roughly )?({_NUM})\s+(days?|weeks?)\b", re.I)),
    ("weekday", re.compile(rf"\b(?:next |this |on |by )?({_WD})\b", re.I)),
    ("month_only", re.compile(rf"\b(?:in|during|from|after|until|till|by)\s+({_MON})\b(?!\s+\d)(?:\s+(\d{{4}}))?", re.I)),
]


@dataclass(frozen=True)
class Found:
    start: int
    end: int
    date: date
    kind: str            # explicit | relative | month_end | month_only


def last_day(year, month):
    return date(year, month, calendar.monthrange(year, month)[1])


def quarter(d):
    return (d.year, (d.month - 1) // 3 + 1)


def first_weekday_after(meeting, weekday):
    delta = (weekday - meeting.weekday()) % 7 or 7
    return meeting + timedelta(days=delta)


def _next_occurrence(meeting, month, day):
    for year in (meeting.year, meeting.year + 1, meeting.year + 2):
        try:
            d = date(year, month, day)
        except ValueError:
            continue
        if d > meeting:
            return d
    return None


def _num(token):
    t = token.lower()
    return int(t) if t.isdigit() else NUMBER_WORDS[t]


def find_dates(text, meeting):
    """Every date expression in `text`, in order of position, resolved against `meeting` (a date)."""
    found = []
    taken = []

    def free(s, e):
        return all(e <= a or s >= b for a, b in taken)

    for kind, rx in PATTERNS:
        for m in rx.finditer(text):
            s, e = m.span()
            if not free(s, e):
                continue
            word = next((g for g in m.groups() if g and g.lower() in ("may", "march")), None)
            if word and word[0].islower():             # the verb or the modal, not the month
                continue
            d, k = None, "explicit"
            try:
                if kind == "explicit":
                    d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                elif kind == "dmy":
                    mon, day, yr = MONTHS[m.group(2).lower()], int(m.group(1)), m.group(3)
                    d = date(int(yr), mon, day) if yr else _next_occurrence(meeting, mon, day)
                elif kind == "mdy":
                    mon, day, yr = MONTHS[m.group(1).lower()], int(m.group(2)), m.group(3)
                    d = date(int(yr), mon, day) if yr else _next_occurrence(meeting, mon, day)
                elif kind == "end_next_month":
                    y, mo = (meeting.year + (meeting.month == 12), meeting.month % 12 + 1)
                    d, k = last_day(y, mo), "month_end"
                elif kind == "end_month":
                    d, k = last_day(meeting.year, meeting.month), "month_end"
                elif kind in ("end_of_month_name", "month_only"):
                    mon, yr = MONTHS[m.group(1).lower()], m.group(2)
                    year = int(yr) if yr else (meeting.year if last_day(meeting.year, mon) > meeting else meeting.year + 1)
                    d, k = last_day(year, mon), ("month_end" if kind == "end_of_month_name" else "month_only")
                elif kind == "tomorrow":
                    d, k = meeting + timedelta(days=1), "relative"
                elif kind == "in_n":
                    n = _num(m.group(1))
                    d, k = meeting + timedelta(days=n * (7 if m.group(2).lower().startswith("week") else 1)), "relative"
                elif kind == "weekday":
                    d, k = first_weekday_after(meeting, WEEKDAYS[m.group(1).lower()]), "relative"
            except (ValueError, KeyError):
                d = None
            if d is None:
                continue
            taken.append((s, e))
            found.append(Found(s, e, d, k))
    return sorted(found, key=lambda f: f.start)
