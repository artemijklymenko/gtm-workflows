"""Quality score: the share of records with no open finding, per object, then a weighted mean."""

OBJECTS = ("accounts", "contacts", "deals")


def universe(state):
    return {"accounts": set(state.accounts), "contacts": set(state.contacts),
            "deals": {d for d, r in state.deals.items() if r["outcome"] == "open"}}


def compute(state, current, rules, cfg):
    """current: list of findings open at the end of the day. Returns per-object counts and shares, and the overall score (0 to 100)."""
    uni = universe(state)
    dirty = {o: set() for o in OBJECTS}
    for f in current:
        if not rules[f["rule_id"]]["counts_in_score"]:
            continue
        rec = f["score_record"]
        ids = rec.split("|")
        o = {"account": "accounts", "contact": "contacts", "deal": "deals", "accounts_pair": "accounts",
             "contacts_pair": "contacts"}.get(f["score_object"])
        if o:
            dirty[o].update(i for i in ids if i in uni[o])
    out, overall = {}, 0.0
    for o in OBJECTS:
        n = len(uni[o])
        clean = n - len(dirty[o])
        share = clean / n if n else 1.0
        out[o] = {"records": n, "clean": clean, "dirty": len(dirty[o]), "score": round(100 * share, 2)}
        overall += cfg["score"]["object_weights"][o] * share
    out["overall"] = round(100 * overall, 2)
    return out
