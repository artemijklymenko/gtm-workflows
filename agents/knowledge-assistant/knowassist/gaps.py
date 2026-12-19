"""Group declined in-domain questions into documentation gaps for the docs owner."""
import re
from collections import Counter

from .textutil import stem, tokens


def _content(question, index, min_idf):
    return {t for t in tokens(question) if index.idf(t) >= min_idf}


def cluster_gaps(records, index, min_idf=2.0, join_at=0.34):
    """Greedy grouping by shared rare words. Returns clusters, largest first. Deterministic."""
    clusters = []
    for rec in sorted(records, key=lambda r: r["q_id"]):
        if rec["status"] != "not_in_documents" or rec["gap_kind"] != "gap":
            continue
        toks = _content(rec["question"], index, min_idf)
        best, best_sim = None, 0.0
        for c in clusters:
            for member in c["tokens"]:
                union = toks | member
                sim = len(toks & member) / len(union) if union else 0.0
                if sim > best_sim:
                    best, best_sim = c, sim
        if best is not None and best_sim >= join_at:
            best["records"].append(rec)
            best["tokens"].append(toks)
        else:
            clusters.append({"records": [rec], "tokens": [toks]})
    out = []
    for c in clusters:
        freq = Counter(t for toks in c["tokens"] for t in toks)
        recs = c["records"]
        words = Counter(w for r in recs for w in re.findall(r"[a-z0-9]+", r["question"].lower()))

        def surface(t):
            forms = [(n, w) for w, n in words.items() if stem(w) == t]
            return sorted(forms, key=lambda x: (-x[0], len(x[1]), x[1]))[0][1] if forms else t
        label = " ".join(surface(t) for t, _ in sorted(freq.items(), key=lambda x: (-x[1], -index.idf(x[0]), x[0]))[:3]) or "unclear"
        out.append({"label": label, "count": len(recs), "first_asked": min(r["asked_on"] for r in recs), "last_asked": max(r["asked_on"] for r in recs),
                    "examples": [r["question"] for r in recs[:3]], "q_ids": [r["q_id"] for r in recs]})
    out.sort(key=lambda c: (-c["count"], c["label"]))
    for n, c in enumerate(out, start=1):
        c["gap_id"] = f"G{n:02d}"
    return out
