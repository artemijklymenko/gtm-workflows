"""Normalisation used by matching and by the safe fixes. Pure functions, no state."""
import re
import unicodedata
from functools import lru_cache

import yaml

from .config import BUILD

_MAPS = None


def maps(path=None):
    global _MAPS
    if path is not None:
        return yaml.safe_load(open(path, encoding="utf-8"))
    if _MAPS is None:
        _MAPS = yaml.safe_load(open(BUILD / "inputs" / "mappings.yaml", encoding="utf-8"))
    return _MAPS


@lru_cache(maxsize=None)
def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c))


@lru_cache(maxsize=None)
def key(s):
    """Lower case, accents folded, & read as and, everything but letters and digits becomes one space."""
    s = fold(s).casefold().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


@lru_cache(maxsize=None)
def _suffixes():
    return frozenset(key(x) for x in maps()["legal_suffixes"])


@lru_cache(maxsize=None)
def norm_name(name):
    toks = key(name).split()
    suf = _suffixes()
    # strip a trailing legal suffix (one or two tokens such as "s p a", "sp z o o")
    for n in (4, 3, 2, 1):
        if len(toks) > n and " ".join(toks[-n:]) in suf:
            toks = toks[:-n]
            break
    return " ".join(toks)


def norm_domain(d):
    d = (d or "").strip().casefold()
    d = re.sub(r"^https?://", "", d)
    d = re.sub(r"^www\.", "", d)
    return d.split("/")[0]


def digits(phone):
    s = (phone or "").strip()
    if s.startswith("00"):
        s = "+" + s[2:]
    return re.sub(r"\D", "", s)


def phone_ok(phone):
    """Blank is allowed (not a defect). A value must be 8 to 15 digits, with only digits, spaces, dashes, brackets and a leading plus."""
    s = (phone or "").strip()
    if not s:
        return True
    if not re.fullmatch(r"\+?[0-9 ()\-]+", s):
        return False
    return 8 <= len(re.sub(r"\D", "", s)) <= 15


_EMAIL = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)*\.[a-z]{2,}")


def email_clean(e):
    return (e or "").strip().casefold()


def email_ok(e):
    return bool(_EMAIL.fullmatch(email_clean(e)))


def collapse(s):
    return re.sub(r"\s+", " ", (s or "").strip())


def _map_lookup(kind):
    out = {}
    for canon, variants in maps()[kind].items():
        out[key(canon)] = canon
        for v in variants:
            out[key(v)] = canon
    return out


@lru_cache(maxsize=None)
def _lookup(kind):
    return _map_lookup(kind)


@lru_cache(maxsize=None)
def canonical(kind, value):
    """Canonical spelling for a country or industry, or None if the value is not in the map."""
    return _lookup(kind).get(key(value))


def city_clean(c):
    c = collapse(c)
    return c.title() if c and (c.isupper() or c.islower()) else c
