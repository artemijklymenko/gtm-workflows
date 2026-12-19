"""Free text from a record is data, never instruction. This module is the one door it leaves through.

Every free-text value that goes into a tool result is cleaned, has contact details masked, is checked for instruction-like
phrases (flagged, never obeyed) and is wrapped in a data fence. Short fixed-vocabulary fields (stage, loss reason from the
known list) are checked against their allowed values instead.
"""
from agentkit.guard import clean_text, fence, find_instruction_like, redact_contact_details

KNOWN_LOSS_REASONS = ("No decision", "Price", "Competitor", "Product gap", "Timing")


class TextGuard:
    """Collects what was flagged during one tool call."""

    def __init__(self, name_chars=80, note_chars=300):
        self.name_chars, self.note_chars = name_chars, note_chars
        self.flags = []
        self.fenced = 0

    def text(self, label, value, max_chars=None):
        """A fenced, cleaned string. Flags instruction-like phrases found before or after cleaning."""
        raw = "" if value is None else str(value)
        limit = max_chars or self.note_chars
        cleaned = redact_contact_details(clean_text(raw, limit))
        phrases = sorted(set(find_instruction_like(raw)) | set(find_instruction_like(cleaned)))
        if phrases:
            self.flags.append({"field": label, "phrases": phrases})
        self.fenced += 1
        return fence(label, cleaned, limit)

    def name(self, label, value):
        return self.text(label, value, self.name_chars)

    def loss_reason(self, value):
        if value in (None, ""):
            return None
        return value if value in KNOWN_LOSS_REASONS else self.text("loss_reason", value, self.name_chars)


def unfence(value):
    """The text inside a data fence, for display. A string without a fence is returned unchanged."""
    if isinstance(value, str) and value.startswith("<untrusted_data") and value.endswith("</untrusted_data>"):
        inner = value.split(">", 1)[1].rsplit("</untrusted_data>", 1)[0]
        return inner.strip("\n")
    return value
