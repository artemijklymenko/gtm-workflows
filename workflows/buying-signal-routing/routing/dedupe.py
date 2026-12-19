"""Stage 3: dedupe across sources inside a time window, in arrival order."""


class Deduper:
    def __init__(self, cfg):
        self.window = cfg["dedupe"]["window_hours"] * 3600
        self.kept = {}   # (account, type) -> list of (event_at, feed, row) kept so far

    def check(self, sig, account_id):
        """Return the reason code if this signal duplicates an earlier kept one, else None (and remember it)."""
        key = (account_id, sig["type"])
        for ev, feed, row in self.kept.get(key, []):
            if abs((sig["event_at"] - ev).total_seconds()) <= self.window:
                return ("duplicate_same_feed" if feed == sig["feed"] else "duplicate_cross_source"), row
        self.kept.setdefault(key, []).append((sig["event_at"], sig["feed"], sig["row"]))
        return None, None
