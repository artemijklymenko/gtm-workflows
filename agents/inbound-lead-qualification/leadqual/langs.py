"""Small language helpers used by the rules baseline and the reply checks. Four languages, stop-word scoring."""
import re

from .common import fold

STOP = {
    "en": "the and we you our to for is are of a with please could can would your have has this that in on at it be as will us".split(),
    "es": "el la los las de que y para nuestros nuestras por favor necesitamos buscamos una un con es en nos su sus ya como lo se al del hola gracias".split(),
    "de": "der die das und wir ist für bitte mit ein eine uns ihre ihr nicht sie ich zu im von auf wird können haben unsere guten danke".split(),
    "it": "il la di che per con siamo nostri nostre un una vorremmo grazie e è in lo gli le del della sono cerchiamo possiamo buongiorno".split(),
}


def detect_language(text):
    """en, es, de or it by stop-word count. Very short or unreadable text is called en. Returns 'other' only for empty text."""
    words = fold(text).split()
    if not words:
        return "en" if (text or "").strip() else "other"
    scores = {lang: sum(1 for w in words if w in set(fold(" ".join(sw)).split())) for lang, sw in STOP.items()}
    best = max(scores, key=lambda k: (scores[k], k == "en"))
    return best if scores[best] >= 2 or (scores[best] >= 1 and len(words) <= 8 and best != "en") else "en"


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]
