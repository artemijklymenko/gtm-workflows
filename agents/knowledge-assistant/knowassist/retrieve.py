"""Retrieve passages for a question: rank, prefer current documents, pull the replacement of a superseded passage."""
from .textutil import tokens


def is_pricing(question, top_passage, cfg):
    q = " " + " ".join(question.lower().replace(",", "").split()) + " "
    words = cfg["pricing"]["trigger_words"]
    if any(f" {w} " in q or f" {w}s " in q for w in words):
        return True
    return bool(top_passage and top_passage["area"] in cfg["pricing"]["trigger_areas"])


def replacement_for(index, passage, terms):
    """The passage in the current version of a superseded document: same heading, else the best match."""
    target = index.current_doc(passage["doc_id"])
    if target == passage["doc_id"]:
        return None
    same = index.by_id.get(f"{target}#{passage['section']}")
    if same:
        return same
    best = [(index.bm25(p["id"], terms), p["id"]) for p in index.passages if p["doc_id"] == target]
    best = [b for b in best if b[0] > 0]
    return index.by_id[sorted(best, key=lambda x: (-x[0], x[1]))[0][1]] if best else None


def retrieve(index, question, cfg, top_k=None):
    """Return a list of {id, rank, score, how} in reading order. `how` is ranked, replacement or pinned."""
    terms = tokens(question)
    k = top_k or cfg["retrieval"]["top_k"]
    ranked = index.search(terms)
    top = ranked[:k]
    chosen = [{"id": pid, "score": round(score, 4), "how": "ranked"} for score, pid in top]
    for entry in list(chosen):                # a replacement always comes before the superseded passage it replaces
        p = index.by_id[entry["id"]]
        if p["status"] != "superseded":
            continue
        rep = replacement_for(index, p, sorted(set(terms))) if cfg["retrieval"].get("pull_replacement", True) else None
        if rep is None:
            continue
        pos = [c["id"] for c in chosen].index(entry["id"])
        existing = [c for c in chosen if c["id"] == rep["id"]]
        if existing:
            if chosen.index(existing[0]) > pos:
                chosen.remove(existing[0])
                chosen.insert(pos, existing[0])
        else:
            chosen.insert(pos, {"id": rep["id"], "score": entry["score"], "how": "replacement"})
    seen = {c["id"] for c in chosen}
    pricing = is_pricing(question, index.by_id[top[0][1]] if top else None, cfg)
    pin = cfg["retrieval"]["discount_policy_passage"]
    if pricing and cfg["retrieval"]["pin_discount_policy"] and pin in index.by_id and pin not in seen:
        chosen.append({"id": pin, "score": 0.0, "how": "pinned"})
    for i, c in enumerate(chosen, start=1):
        c["rank"] = i
    return chosen, pricing
