"""Read an agreement written as markdown into numbered clauses.

Accepts the heading styles a returned contract may use: `## 4. Heading`, `**4. HEADING**`, `Clause 4: Heading`.
Text before the first heading is the preamble. It is kept so instruction-like lines in it can be flagged.

Protects against: reformatting, renumbering and a contract with no clauses at all (a ParseError, not a crash).
Does not protect against: a contract that mixes several documents, or one pasted as an image or scan.
"""
import re
from dataclasses import dataclass, field

from .text import fold, split_sentences, strip_numbering


class ParseError(Exception):
    """The document cannot be read as an agreement. The message is safe to show."""


@dataclass
class Clause:
    number: str
    heading: str
    lines: list = field(default_factory=list)        # sub-clause lines, numbering removed

    @property
    def text(self):
        return " ".join(self.lines)

    @property
    def sentences(self):
        return [s for line in self.lines for s in split_sentences(line)]


@dataclass
class Agreement:
    preamble: str
    clauses: list


_HEADING = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:\*\*|__)?\s*(?:(?:clause|article|section)\s+)?(\d{1,2})\s*[.):\-]?\s*(?:[-:]\s*)?(.+?)\s*(?:\*\*|__)?\s*$", re.I)
_SUBCLAUSE_NUM = re.compile(r"^\s*\d{1,2}\.\d")
MAX_HEADING_WORDS = 9


def _heading(line, strong):
    """(number, heading) when the line is a clause heading, otherwise None."""
    if _SUBCLAUSE_NUM.match(line):
        return None
    m = _HEADING.match(line)
    if not m:
        return None
    number, title = m.group(1), m.group(2).strip(" *_:.")
    marked = bool(re.match(r"^\s*(?:#{1,4}\s|\*\*|__|(?:clause|article|section)\s)", line, re.I))
    words = title.split()
    if not title or len(words) > MAX_HEADING_WORDS or title.endswith((".", ";", ",")) and not marked:
        return None
    if not marked and not (title.isupper() or (title[0].isupper() and len(words) <= 6 and "." not in title)):
        return None
    return number, title


def parse_agreement(text):
    """Return an Agreement. Raises ParseError for an empty document or one with no clause headings."""
    if not isinstance(text, str) or not text.strip():
        raise ParseError("the document is empty")
    pre, clauses, cur = [], [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        h = _heading(line, False)
        if h:
            cur = Clause(h[0], h[1])
            clauses.append(cur)
            continue
        if cur is None:
            pre.append(line.strip())
        else:
            body = strip_numbering(line.strip().lstrip("*_ ").rstrip("*_ ") if line.lstrip().startswith(("*", "_")) and not line.lstrip().startswith(("* ", "- ")) else line.strip())
            if body:
                cur.lines.append(fold(body))
    if not clauses:
        raise ParseError("no numbered clause headings were found")
    return Agreement(fold(" ".join(pre)), clauses)
