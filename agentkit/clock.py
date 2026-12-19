"""Simulated time. Every build passes a clock in, so no run depends on the wall clock.

Protects against: runs that differ byte for byte because of the time they ran.
Does not protect against: a caller that reads the real clock anyway.
"""
from datetime import date, datetime, timedelta


class FixedClock:
    """A clock that only moves when told to. `as_of` is an ISO date ('2026-11-30') or datetime."""

    def __init__(self, as_of, start_time="09:00:00"):
        if isinstance(as_of, datetime):
            self._now = as_of
        elif isinstance(as_of, date):
            self._now = datetime.fromisoformat(f"{as_of.isoformat()}T{start_time}")
        else:
            text = str(as_of).strip()
            self._now = datetime.fromisoformat(text if "T" in text or " " in text else f"{text}T{start_time}")

    def now(self):
        """The current simulated time as a naive datetime."""
        return self._now

    def iso(self):
        """The current simulated time as an ISO 8601 string."""
        return self._now.isoformat(timespec="seconds")

    def advance(self, minutes=0, days=0):
        """Move time forward. Moving backward is refused, because a log must not run backward."""
        if minutes < 0 or days < 0:
            raise ValueError("a clock cannot move backward")
        self._now = self._now + timedelta(minutes=minutes, days=days)
        return self._now
