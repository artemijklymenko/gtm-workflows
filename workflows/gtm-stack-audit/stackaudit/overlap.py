"""Capability overlap between tools, weighted by what is actually used, and the plain count it is compared with."""
from .config import eur


def weighted_cover(x, y):
    """Share of X's real use that Y could carry. x, y: {capability: (level, usage share)}."""
    total = sum(v[1] for v in x.values())
    if total <= 0:
        return 0.0
    acc = 0.0
    for cap, (lx, sx) in x.items():
        if cap in y:
            acc += sx * min(lx, y[cap][0]) / lx
    return acc / total


def plain_cover(x, y):
    """Share of X's capabilities that Y also holds at any level."""
    return sum(1 for cap in x if cap in y) / len(x) if x else 0.0


def lost_when_retired(x, y):
    """Capabilities of X that Y does not carry at the same level, with the share of X's use each one holds. Held-but-unused ones are separate."""
    total = sum(v[1] for v in x.values()) or 1.0
    lost, unused = [], []
    for cap in sorted(x):
        lx, sx = x[cap]
        ly = y.get(cap, (0, 0))[0]
        if sx == 0:
            if ly < lx:
                unused.append(cap)
            continue
        gap = (lx - min(lx, ly)) / lx
        if gap > 0:
            lost.append((cap, "none" if ly == 0 else "partial", sx / total * gap))
    return lost, unused


def pick_retire(a, b, cov_a_by_b, cov_b_by_a, active, cost_per_active, protected, thr):
    """Which tool of a pair can go. Only a tool whose own cover by the other reaches the threshold. Returns (retire, keep, how)."""
    can = []
    if cov_a_by_b >= thr and a not in protected:
        can.append(a)
    if cov_b_by_a >= thr and b not in protected:
        can.append(b)
    if not can:
        return None, None, "none can go"
    if len(can) == 1:
        r = can[0]
        return r, (b if r == a else a), "only one direction is covered"
    # both directions covered: fewer active users goes, then the higher cost per active user, then the id
    def key(t):
        cpa = cost_per_active.get(t)
        return (active.get(t, 0), -(cpa if cpa is not None else 0), t)
    r = sorted(can, key=key)[0]
    return r, (b if r == a else a), "both directions covered, fewer active users goes"


def pair_table(data, cfg, active, cost_per_active):
    thr = cfg["overlap"]["threshold"]
    protected = {t for t, v in data.tools.items() if v["category"] in cfg["plan"]["protected_categories"]}
    ids = sorted(data.caps)
    rows = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            ca, cb = data.caps[a], data.caps[b]
            w_ab, w_ba = weighted_cover(ca, cb), weighted_cover(cb, ca)
            p_ab, p_ba = plain_cover(ca, cb), plain_cover(cb, ca)
            ws, ps = max(w_ab, w_ba), max(p_ab, p_ba)
            shared = sorted(set(ca) & set(cb))
            wr, wk, how = pick_retire(a, b, w_ab, w_ba, active, cost_per_active, protected, thr)
            pr, pk, _ = pick_retire(a, b, p_ab, p_ba, active, cost_per_active, protected, thr)
            lost, unused = ([], [])
            if wr:
                lost, unused = lost_when_retired(data.caps[wr], data.caps[wk])
            lo, hi = sorted((active.get(a, 0), active.get(b, 0)))
            rows.append({"tool_a": a, "tool_b": b, "shared_capabilities": len(shared), "cover_a_by_b": w_ab, "cover_b_by_a": w_ba, "weighted_score": ws,
                         "plain_a_by_b": p_ab, "plain_b_by_a": p_ba, "plain_score": ps,
                         "flag_weighted": ws >= thr, "flag_plain": ps >= thr, "retire_weighted": wr, "keep_weighted": wk, "retire_plain": pr, "keep_plain": pk,
                         "how": how if wr else "", "active_a": active.get(a, 0), "active_b": active.get(b, 0),
                         "usage_similar": bool(hi) and lo / hi >= cfg["overlap"]["close_call_ratio"],
                         "lost": lost, "unused_held": unused})
    return rows


def compare_methods(pairs):
    """Does the weighting change any flag or any retire recommendation?"""
    fw = {(p["tool_a"], p["tool_b"]) for p in pairs if p["flag_weighted"]}
    fp = {(p["tool_a"], p["tool_b"]) for p in pairs if p["flag_plain"]}
    rw = {p["retire_weighted"] for p in pairs if p["flag_weighted"] and p["retire_weighted"]}
    rp = {p["retire_plain"] for p in pairs if p["flag_plain"] and p["retire_plain"]}
    return {"flag_weighted": sorted(fw), "flag_plain": sorted(fp), "only_weighted": sorted(fw - fp), "only_plain": sorted(fp - fw),
            "retire_weighted": sorted(rw), "retire_plain": sorted(rp), "retire_only_weighted": sorted(rw - rp), "retire_only_plain": sorted(rp - rw)}
