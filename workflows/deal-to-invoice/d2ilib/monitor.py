"""Monitor: three signals that show the sync has stopped. Thresholds are in config.

1. Queue age: the oldest invoice that passed the gate and is not in finance, not counting items waiting for a person (rejected).
2. Error rate: share of failed finance calls (timeouts, unavailable) in a window, with a minimum number of calls.
3. Reconciliation gap: missing invoices at the last daily run, not counting rejected ones (a person owns those).
"""
from .sender import PERSON


class Monitor:
    def __init__(self, cfg):
        self.c = cfg["monitor"]
        self.alerts = []                 # (time, signal, value)
        self.first_alert = {}
        self.evaluations = 0
        self.series = []                 # (time, queue age, error rate, recon gap), for the detection chart

    def evaluate(self, now, sender, last_recon):
        c = self.c
        age = sender.queue_age_minutes(now)
        rate, calls = sender.error_rate(now, c["error_window_minutes"])
        gap = len([f for f in (last_recon or []) if f.kind == "missing" and f.queue_state not in PERSON])
        fired = {"queue_age": age >= c["queue_age_minutes"],
                 "error_rate": calls >= c["error_min_calls"] and rate >= c["error_rate"],
                 "recon_gap": gap >= c["recon_gap_count"]}
        values = {"queue_age": age, "error_rate": rate, "recon_gap": gap}
        self.evaluations += 1
        self.series.append((now, age, rate, gap))
        for s, on in fired.items():
            if on:
                self.alerts.append((now, s, values[s]))
                self.first_alert.setdefault(s, now)
        return {s: on for s, on in fired.items() if on}

    def first_after(self, signal, t, until=None):
        """First alert of `signal` at or after t (and at or before `until`, if given), or None."""
        for when, s, _ in self.alerts:
            if s == signal and when >= t and (until is None or when <= until):
                return when
        return None
