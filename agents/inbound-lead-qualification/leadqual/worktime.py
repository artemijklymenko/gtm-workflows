"""Working time: company calendar, rep availability, working minutes between two moments."""
from datetime import datetime, time, timedelta

from .common import as_date


def _t(text):
    h, m = str(text).split(":")
    return time(int(h), int(m))


class WorkCalendar:
    def __init__(self, cfg, crm):
        c = cfg["clock"]
        self.start, self.end = _t(c["working_hours"]["start"]), _t(c["working_hours"]["end"])
        self.holidays = {as_date(h) for h in c["holidays"]}
        self.crm = crm
        self.limit_days = 90

    def company_day(self, d):
        return d.weekday() < 5 and d not in self.holidays

    def rep_day(self, rep_id, d):
        """The rep is employed, not absent, and it is a company working day."""
        return self.company_day(d) and self.crm.employed(rep_id, d) and not self.crm.absent(rep_id, d)

    def window(self, d):
        return datetime.combine(d, self.start), datetime.combine(d, self.end)

    def next_company_day(self, t):
        """The working day on which a lead sent at `t` is first seen: today if before closing, else the next company day."""
        d = t.date()
        if self.company_day(d) and t < datetime.combine(d, self.end):
            return d
        d += timedelta(days=1)
        while not self.company_day(d):
            d += timedelta(days=1)
        return d

    def in_hours(self, rep_id, t):
        s, e = self.window(t.date())
        return self.rep_day(rep_id, t.date()) and s <= t < e

    def next_open(self, rep_id, t):
        """The first moment at or after `t` when the rep is at work. None if there is none within the search limit."""
        d = t.date()
        for _ in range(self.limit_days):
            if self.rep_day(rep_id, d):
                s, e = self.window(d)
                if t < e:
                    return max(t, s)
            d += timedelta(days=1)
        return None

    def working_minutes(self, rep_id, a, b):
        """Minutes inside the rep's working windows between a and b."""
        if b <= a:
            return 0.0
        total, d = 0.0, a.date()
        while d <= b.date():
            if self.rep_day(rep_id, d):
                s, e = self.window(d)
                lo, hi = max(a, s), min(b, e)
                if hi > lo:
                    total += (hi - lo).total_seconds() / 60
            d += timedelta(days=1)
        return total

    def add_working_minutes(self, rep_id, t, minutes):
        """The moment `minutes` of the rep's working time after `t`. None if the rep is never at work in the search limit."""
        cur = self.next_open(rep_id, t)
        left = float(minutes)
        for _ in range(self.limit_days):
            if cur is None:
                return None
            _, e = self.window(cur.date())
            room = (e - cur).total_seconds() / 60
            if left <= room:
                return cur + timedelta(minutes=left)
            left -= room
            cur = self.next_open(rep_id, e)
        return None
