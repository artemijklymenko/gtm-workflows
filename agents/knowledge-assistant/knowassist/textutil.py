"""Tokens, a light stemmer and a sentence splitter. Shared by the index, the baseline and the checks."""
import re

STOP = frozenset("""a an the of to for in on at by and or but if as is are was were be been being do does did can could should would will
shall may might it its this that these those there their they them what which who whom whose how when where why with without from
into about than then so such not no yes any all some each per also have has had having get got many much more most very just
tell please pls thx hey quick""".split() + ["em"[::-1]])
_SUFFIXES = ("ations", "ation", "ings", "ing", "ers", "er", "ies", "es", "ed", "ly", "s", "e")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\[])")


def stem(word):
    if len(word) <= 3 or word.isdigit():
        return word
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            return word[:-len(suf)] + ("y" if suf == "ies" else "")
    return word


def tokens(text, keep_stop=False):
    text = re.sub(r"(?<=\d),(?=\d{3})", "", str(text).lower())
    out = []
    for w in _TOKEN_RE.findall(text):
        if not keep_stop and w in STOP:
            continue
        out.append(stem(w))
    return out


def sentences(text):
    """Sentences of a passage. Each line is split on its own, so a metadata line or a list item is one sentence."""
    out = []
    for line in str(text).split("\n"):
        line = line.strip()
        if not line:
            continue
        out += [s.strip() for s in _SENT_RE.split(line) if s.strip()]
    return out
