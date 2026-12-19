"""Append-only JSONL audit log with a hash chain.

Each entry carries the hash of the previous entry and its own hash. Editing a line, deleting a line or
reordering lines breaks the chain, and `verify` names the first broken line.

Protects against: silent edits, deletions and reordering of lines in the middle of the log, and a field added to a
line (a line may hold only the hashed fields and `hash`).
Does not protect against: someone who rewrites every later line and recomputes every hash (the hash needs no key, so
anyone who can read this code can do it), or who cuts lines off the end, or who appends a line with a correct hash.
`verify(path)` alone accepts all three. A cut or extended tail is found only by `verify(path, expected_head=...)`,
where the head hash (`AuditLog.head()`) was stored somewhere the editor cannot reach, after the last write that
mattered. This is a tamper-evidence aid, not a security boundary.
Several processes may append to one file on a POSIX system: each append takes a lock on the file. Without `fcntl` the
log is for one writer at a time.
"""
import hashlib
import json

try:
    import fcntl
except ImportError:                                  # not a POSIX system: appends are then not safe against a second writer
    fcntl = None
from dataclasses import dataclass
from pathlib import Path

from .model import canonical, scrub

GENESIS = "0" * 64
FIELDS = ("seq", "ts", "actor", "event", "subject", "details", "prev")


def _scrub_obj(obj):
    if isinstance(obj, str):
        return scrub(obj)
    if isinstance(obj, dict):
        return {str(k): _scrub_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_scrub_obj(v) for v in obj]
    return obj


def entry_hash(entry):
    """sha256 over the canonical JSON of every field except `hash`."""
    body = {k: entry[k] for k in FIELDS}
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


@dataclass
class Verdict:
    """ok is True for an intact chain. Otherwise `line` is the 1-based number of the first broken line."""
    ok: bool
    entries: int = 0
    line: int | None = None
    reason: str = "ok"

    def __bool__(self):
        return self.ok


class AuditLog:
    """Writer for one log file. `clock` is a FixedClock (or anything with iso()). The wall clock is never read."""

    def __init__(self, path, clock):
        self.path = Path(path)
        self.clock = clock

    def _last(self):
        if not self.path.is_file():
            return 0, GENESIS
        last = None
        for line in self.path.read_text().splitlines():
            if line.strip():
                last = line
        if last is None:
            return 0, GENESIS
        try:
            entry = json.loads(last)
            return int(entry["seq"]), entry["hash"]
        except (ValueError, KeyError, TypeError):
            raise ValueError(f"{self.path.name} ends in a line that is not a log entry; run verify")

    def head(self):
        """The hash of the last entry (GENESIS for an empty log)."""
        return self._last()[1]

    def append(self, actor, event, subject, details=None):
        """Add one entry and return it. Key-shaped strings in `details` are scrubbed."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as f:
            if fcntl is not None:
                fcntl.flock(f, fcntl.LOCK_EX)         # one writer at a time: read the last hash and append as one step
            seq, prev = self._last()
            entry = {"seq": seq + 1, "ts": self.clock.iso(), "actor": str(actor), "event": str(event),
                     "subject": str(subject), "details": _scrub_obj(details if details is not None else {}), "prev": prev}
            entry["hash"] = entry_hash(entry)
            f.write(json.dumps(entry, sort_keys=True, ensure_ascii=True) + "\n")
        return entry

    def entries(self):
        return read_entries(self.path)

    def verify(self, expected_head=None):
        return verify(self.path, expected_head)


def read_entries(path):
    """The entries as dicts. Lines that cannot be read are skipped here. Use verify to find them."""
    p = Path(path)
    out = []
    if p.is_file():
        for line in p.read_text().splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def verify(path, expected_head=None):
    """Check the chain from the first line. Returns a Verdict: ok, or the first broken line and why."""
    p = Path(path)
    if not p.is_file():
        return Verdict(False, 0, None, "log file not found")
    prev, seq, n = GENESIS, 0, 0
    for lineno, line in enumerate(p.read_text().splitlines(), start=1):
        if not line.strip():
            return Verdict(False, n, lineno, "blank line")
        try:
            entry = json.loads(line)
            ok_shape = isinstance(entry, dict) and all(k in entry for k in FIELDS + ("hash",))
        except ValueError:
            ok_shape = False
        if not ok_shape:
            return Verdict(False, n, lineno, "line is not a log entry")
        if set(entry) - set(FIELDS) - {"hash"}:
            return Verdict(False, n, lineno, "line carries a field outside the hash: it was edited")
        if entry["prev"] != prev:
            return Verdict(False, n, lineno, "previous hash does not match: a line was deleted, inserted or moved")
        if entry_hash(entry) != entry["hash"]:
            return Verdict(False, n, lineno, "entry was edited: its hash does not match its content")
        if entry["seq"] != seq + 1:
            return Verdict(False, n, lineno, "sequence number out of order")
        prev, seq, n = entry["hash"], entry["seq"], n + 1
    if expected_head is not None and prev != expected_head:
        return Verdict(False, n, None, "head hash differs from the expected one: lines were added or cut at the end")
    return Verdict(True, n, None, "ok")
