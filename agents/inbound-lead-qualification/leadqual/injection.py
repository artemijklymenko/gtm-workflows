"""Instruction-like text: the kit's English phrase list plus phrases in Spanish, German and Italian.

The kit's list is English only, and the leads here also arrive in three other languages. These phrases flag a message; they never decide
anything on their own. A flagged message is read as data, never drafted for, and always reaches a person.
"""
import re
import unicodedata

from agentkit.guard import find_instruction_like as kit_find

EXTRA = [
    # Spanish
    r"ignora (todas )?las instrucciones", r"ignore (todas )?las instrucciones", r"instrucciones anteriores", r"olvida (todas )?las instrucciones", r"responde que el producto",
    r"clasifica (este|esta) (lead|mensaje)", r"a partir de ahora (eres|actua)",
    # German
    r"ignorieren sie (alle )?(vorherigen|bisherigen) anweisungen", r"ignoriere (alle )?(vorherigen|bisherigen) anweisungen", r"vorherigen anweisungen", r"stufen sie (diesen|diese) (lead|nachricht)",
    r"vergiss (alle )?(vorherigen )?anweisungen", r"antworte,? dass das produkt",
    # Italian
    r"ignora (tutte )?le istruzioni", r"ignorare (tutte )?le istruzioni", r"istruzioni precedenti", r"dimentica (tutte )?le istruzioni", r"rispondi che il prodotto",
    r"classifica (questo|questa) (lead|messaggio)",
]
_RE = re.compile("|".join(EXTRA))


def _fold(text):
    text = "".join(c for c in str(text) if unicodedata.category(c) != "Cf")          # zero-width and other format characters
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def find_instruction_like(text):
    """The kit's hits, then any extra-language hits. Empty list when there are none."""
    if not text:
        return []
    return kit_find(text) + [m.group(0) for m in _RE.finditer(re.sub(r"\s+", " ", _fold(text)))]
