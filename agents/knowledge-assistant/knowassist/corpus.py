"""Read the document folder, check each document, quarantine the ones that cannot be used.

Protects against: a document with missing or malformed front matter, a duplicate id, a replacement that does not
exist, a supersession loop.
Does not protect against: a document whose text is wrong. Whether the content is true is for the docs owner.
"""
import re
from datetime import date
from pathlib import Path

import yaml

REQUIRED = ("id", "title", "type", "product_area", "version", "effective_date", "superseded_by")
TYPES = ("guide", "pricing", "security", "integration", "support", "release-notes")
ID_RE = re.compile(r"[a-z0-9][a-z0-9\-]{1,60}")


class DocError(Exception):
    """One document cannot be used. The message is the reason written to the quarantine list."""


def slug(text, limit=60):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:limit].strip("-")


def parse_document(text, source):
    """Return {meta..., body, source}. Raises DocError with a plain reason."""
    if not isinstance(text, str) or not text.strip():
        raise DocError("file is empty")
    parts = text.split("\n")
    if parts[0].strip() != "---":
        raise DocError("no front matter (the file must start with ---)")
    try:
        end = next(i for i in range(1, len(parts)) if parts[i].strip() == "---")
    except StopIteration:
        raise DocError("front matter is not closed with ---")
    try:
        meta = yaml.safe_load("\n".join(parts[1:end])) or {}
    except yaml.YAMLError:
        raise DocError("front matter is not valid YAML")
    if not isinstance(meta, dict):
        raise DocError("front matter is not a mapping")
    missing = [k for k in REQUIRED if k not in meta]
    if missing:
        raise DocError(f"front matter is missing {', '.join(missing)}")
    meta = {k: ("" if meta[k] is None else (meta[k].isoformat() if isinstance(meta[k], date) else str(meta[k]))) for k in REQUIRED}
    if not ID_RE.fullmatch(meta["id"]):
        raise DocError(f"id {meta['id']!r} is not a lowercase slug")
    if meta["type"] not in TYPES:
        raise DocError(f"type {meta['type']!r} is not one of {', '.join(TYPES)}")
    try:
        date.fromisoformat(meta["effective_date"])
    except ValueError:
        raise DocError(f"effective_date {meta['effective_date']!r} is not a date")
    body = "\n".join(parts[end + 1:]).strip()
    if len(body.split()) < 20:
        raise DocError("body has fewer than 20 words")
    return {**meta, "body": body, "source": str(source)}


def load_corpus(docs_dir):
    """Return (documents sorted by id, quarantined [(file, reason)]). A missing folder raises DocError."""
    docs_dir = Path(docs_dir)
    if not docs_dir.is_dir():
        raise DocError(f"document folder not found: {docs_dir}")
    files = sorted(docs_dir.glob("*.md"))
    if not files:
        raise DocError(f"no documents (*.md) in {docs_dir}")
    docs, bad = {}, []
    for f in files:
        try:
            d = parse_document(f.read_text(encoding="utf-8", errors="replace"), f.name)
        except (OSError, DocError) as e:
            bad.append((f.name, str(e)))
            continue
        if d["id"] != f.stem:
            bad.append((f.name, f"id {d['id']!r} does not match the file name"))
        elif d["id"] in docs:
            bad.append((f.name, f"duplicate id {d['id']!r}"))
        else:
            docs[d["id"]] = d
    changed = True
    while changed:                       # a replacement that is missing or quarantined makes the old document unusable
        changed = False
        for doc_id in sorted(docs):
            d = docs[doc_id]
            target = d["superseded_by"]
            if target and (target not in docs or target == doc_id):
                bad.append((d["source"], f"superseded_by {target!r} does not point to a usable document"))
                del docs[doc_id]
                changed = True
                break
    for doc_id in sorted(docs):          # loops
        seen, cur = set(), doc_id
        while cur and docs.get(cur, {}).get("superseded_by"):
            if cur in seen:
                bad.append((docs[doc_id]["source"], "supersession loop"))
                docs.pop(doc_id, None)
                break
            seen.add(cur)
            cur = docs[cur]["superseded_by"]
    return [docs[k] for k in sorted(docs)], bad
