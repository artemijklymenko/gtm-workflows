"""A simulated clock. Working hours only. No wall clock anywhere."""
import datetime as dt


def _hm(s):
    h, m = s.split(":")
    return dt.time(int(h), int(m))


class Clock:
    def __init__(self, cfg):
        c = cfg["clock"]
        self.start, self.end = _hm(c["work_start"]), _hm(c["work_end"])
        self.c = c

    def is_working_day(self, d):
        return d.weekday() < 5

    def at(self, d, hm):
        return dt.datetime.combine(d, _hm(hm) if isinstance(hm, str) else hm)

    def next_working_day(self, d):
        d = d + dt.timedelta(days=1)
        while not self.is_working_day(d):
            d += dt.timedelta(days=1)
        return d

    def add_working_days(self, d, n):
        for _ in range(n):
            d = self.next_working_day(d)
        return d

    def next_open(self, t):
        """The first moment at or after t that falls inside working hours."""
        d = t.date()
        if self.is_working_day(d):
            if t.time() < self.start:
                return dt.datetime.combine(d, self.start)
            if t.time() <= self.end:
                return t
        return dt.datetime.combine(self.next_working_day(d), self.start)

    def end_of_day(self, t):
        return dt.datetime.combine(self.next_open(t).date(), self.end)

    def working_minutes(self, a, b):
        """Minutes inside working hours between a and b."""
        if b <= a:
            return 0.0
        total, d = 0.0, a.date()
        while d <= b.date():
            if self.is_working_day(d):
                lo = max(a, dt.datetime.combine(d, self.start))
                hi = min(b, dt.datetime.combine(d, self.end))
                if hi > lo:
                    total += (hi - lo).total_seconds() / 60.0
            d += dt.timedelta(days=1)
        return total

    def export_arrival(self, event_end):
        return event_end + dt.timedelta(minutes=self.c["export_lag_minutes"])

    def late_arrival(self, event_end):
        return self.at(self.next_working_day(event_end.date()), self.c["late_arrival_time"])

    def run_end(self, run_start, rows):
        mins = self.c["run_base_minutes"] + self.c["run_minutes_per_row"] * rows
        return run_start + dt.timedelta(seconds=round(mins * 60))

    def next_batch(self, t):
        """The next nurture batch at or after t."""
        d = t.date()
        cand = self.at(d, self.c["nurture_batch_time"])
        if self.is_working_day(d) and cand >= t:
            return cand
        return self.at(self.next_working_day(d), self.c["nurture_batch_time"])
