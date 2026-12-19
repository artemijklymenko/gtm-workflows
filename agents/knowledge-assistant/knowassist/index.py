"""Split documents into passages and rank them with BM25 written here. No search library, no embeddings.

Protects against: a superseded passage winning by default, and an instruction hidden in a document reaching a model
(flagged lines are removed from the passage text and listed).
Does not protect against: a good answer ranking below the cut-off. Retrieval misses are scored in the evals.
"""
import math
import re
from collections import Counter

from agentkit.guard import find_instruction_like

from .corpus import slug
from .textutil import tokens

HEADING_RE = re.compile(r"^##\s+(.*\S)\s*$")
H1_RE = re.compile(r"^#\s+(.*\S)\s*$")
META_RE = re.compile(r"^(Capability|Available on|Guide|Segments):\s*(.+?)\s*$")
CITE_RE = re.compile(r"^[a-z0-9][a-z0-9\-]*#[a-z0-9][a-z0-9\-]*$")


def split_passages(doc):
    """Passages of one document: the text before the first ## heading is `intro`, then one per heading."""
    chunks, heading, lines = [], "Introduction", []
    first = True
    for line in doc["body"].split("\n"):
        h = HEADING_RE.match(line)
        if h:
            chunks.append((heading, "\n".join(lines).strip(), first))
            heading, lines, first = h.group(1), [], False
        elif H1_RE.match(line) and first and not chunks:
            continue
        else:
            lines.append(line)
    chunks.append((heading, "\n".join(lines).strip(), first and not chunks))
    passages, used = [], set()
    for i, (heading, text, is_intro) in enumerate(chunks):
        if is_intro and i == 0:
            sec = "intro"
        else:
            sec = slug(heading) or f"section-{i}"
        while sec in used:
            sec += "-x"
        used.add(sec)
        if not text and not is_intro:
            continue
        passages.append({"id": f"{doc['id']}#{sec}", "doc_id": doc["id"], "section": sec, "heading": heading if sec != "intro" else doc["title"],
                         "text": text, "doc_title": doc["title"], "area": doc["product_area"], "version": doc["version"],
                         "effective_date": doc["effective_date"], "type": doc["type"]})
    return [p for p in passages if p["text"]]


def passage_meta(passage):
    """The structured lines of a release item: Capability, Available on, Guide, Segments."""
    meta = {}
    for line in passage["text"].split("\n"):
        m = META_RE.match(line.strip())
        if m:
            meta[m.group(1)] = m.group(2)
    return meta


def clean_flagged(passage):
    """Remove lines that look like instructions to a model. Returns (passage, removed lines)."""
    keep, removed = [], []
    for line in passage["text"].split("\n"):
        if find_instruction_like(line):
            removed.append(line.strip())
        else:
            keep.append(line)
    out = dict(passage)
    out["text"] = "\n".join(keep).strip()
    return out, removed


class Index:
    def __init__(self, docs, cfg):
        self.cfg = cfg["index"]
        self.docs = {d["id"]: d for d in docs}
        self.flags = []                    # (passage id, removed line)
        self.passages, self.by_id = [], {}
        for d in docs:
            for p in split_passages(d):
                p, removed = clean_flagged(p)
                for line in removed:
                    self.flags.append((p["id"], line))
                if not p["text"].strip():
                    continue               # nothing left once the hostile line is gone
                sup = d["superseded_by"]
                p["status"] = "superseded" if sup else "current"
                p["superseded_by"] = sup
                self.passages.append(p)
                self.by_id[p["id"]] = p
        w = int(self.cfg["title_weight"])
        self._tf, self._len = {}, {}
        df = Counter()
        for p in self.passages:
            toks = tokens(p["text"]) + w * (tokens(p["doc_title"]) + tokens(p["heading"]))
            self._tf[p["id"]] = Counter(toks)
            self._len[p["id"]] = len(toks)
            df.update(set(toks))
        self.n = len(self.passages)
        self.avg = sum(self._len.values()) / self.n if self.n else 0.0
        self.df = df
        self.vocab = set(df)

    def idf(self, term):
        n = self.df.get(term, 0)
        return math.log(1 + (self.n - n + 0.5) / (n + 0.5))

    def bm25(self, pid, terms):
        k1, b = self.cfg["k1"], self.cfg["b"]
        tf, dl = self._tf[pid], self._len[pid]
        score = 0.0
        for t in terms:
            f = tf.get(t, 0)
            if f:
                score += self.idf(t) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / self.avg))
        return score

    def search(self, question_tokens, apply_status=True):
        """[(score, passage id)] best first, passages with a score above zero only. Ties break on id."""
        terms = sorted(set(question_tokens))
        out = []
        for p in self.passages:
            s = self.bm25(p["id"], terms)
            if s > 0:
                if apply_status and p["status"] == "superseded":
                    s *= self.cfg["superseded_multiplier"]
                out.append((s, p["id"]))
        out.sort(key=lambda x: (-x[0], x[1]))
        return out

    def current_doc(self, doc_id):
        """Follow superseded_by to the document that applies now."""
        seen = set()
        while self.docs[doc_id]["superseded_by"] and doc_id not in seen:
            seen.add(doc_id)
            doc_id = self.docs[doc_id]["superseded_by"]
        return doc_id
