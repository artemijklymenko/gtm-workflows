"""Proposed coverage map: a plain greedy rule under stated constraints."""
import copy
from collections import defaultdict

from . import stats


def check_constraints(coverage, manager_of, largest, cfg):
    """Return a list of constraint violations (empty when the map is valid).
    coverage: rep_id -> set of segment ids. manager_of: rep_id -> manager id. largest: set of segment ids."""
    c = cfg["constraints"]
    problems = []
    for ae, segs in sorted(coverage.items()):
        if not c["min_segments_per_ae"] <= len(segs) <= c["max_segments_per_ae"]:
            problems.append(f"{ae} covers {len(segs)} segments")
        if len(segs & largest) > c["max_largest_per_ae"]:
            problems.append(f"{ae} covers {len(segs & largest)} of the largest segments")
    per_seg = defaultdict(int)
    for segs in coverage.values():
        for s in segs:
            per_seg[s] += 1
    for s, n in sorted(per_seg.items()):
        if n < c["min_aes_per_segment"]:
            problems.append(f"{s} has {n} AE")
    team = defaultdict(int)
    for ae, segs in coverage.items():
        team[manager_of[ae]] += len(segs)
    if team and max(team.values()) - min(team.values()) > c["max_team_slot_gap"]:
        problems.append("team slot gap %d" % (max(team.values()) - min(team.values())))
    return problems


def slot_changes(current, proposed):
    """List of ('add'|'drop', ae, segment) between two maps."""
    out = []
    for ae in sorted(current):
        for s in sorted(proposed[ae] - current[ae]):
            out.append(("add", ae, s))
        for s in sorted(current[ae] - proposed[ae]):
            out.append(("drop", ae, s))
    return out


def within_change_limits(current, proposed, cfg):
    """True when total and per-AE slot changes are inside the limits."""
    ch = slot_changes(current, proposed)
    per = defaultdict(int)
    for _, ae, _ in ch:
        per[ae] += 1
    c = cfg["constraints"]
    return len(ch) <= c["max_slot_changes_total"] and all(v <= c["max_slot_changes_per_ae"] for v in per.values())


def drop_candidates(analysis, coverage, cfg):
    """Covered cells with enough deals and enough probability of being worse than the segment average.
    Strongest first. A thin cell never appears here."""
    ev = cfg["evidence"]
    out = [c for (ae, s), c in analysis["cells"].items()
           if s in coverage.get(ae, set()) and c["closed"] >= ev["min_deals_for_move"]
           and c["p_below"] >= ev["bar_probability"]]
    return sorted(out, key=lambda c: -c["p_below"])


def add_candidates(analysis, coverage, segment, cfg):
    """AEs not covering the segment whose own cell there clears the bar (direct evidence only).
    Each item is (probability, rep_id, cell), strongest first. A thin cell never appears."""
    ev = cfg["evidence"]
    out = []
    for ae in coverage:
        if segment in coverage[ae]:
            continue
        cell = analysis["cells"].get((ae, segment))
        if cell and cell["closed"] >= ev["min_deals_for_move"] and cell["p_above"] >= ev["bar_probability"]:
            out.append((cell["p_above"], ae, cell))
    return sorted(out, key=lambda x: -x[0])


def is_valid(trial, current, manager_of, largest, cfg, load_ok):
    """A trial map is valid when it meets every constraint, stays inside the change limits and keeps capacity."""
    return (not check_constraints(trial, manager_of, largest, cfg) and within_change_limits(current, trial, cfg)
            and (load_ok is None or load_ok(trial)))


def swap_in_best_replacement(cell, proposed, candidates, ok, log):
    """Step A: replace the dropped AE with the best candidate whose swap is valid. Returns (new map, move) or (None, None)."""
    ae, seg = cell["rep_id"], cell["segment_id"]
    for prob, new_ae, new_cell in candidates:
        trial = copy.deepcopy(proposed)
        trial[ae].discard(seg)
        trial[new_ae].add(seg)
        if not ok(trial):
            log.append(f"Step 3: {new_ae} into {seg} blocked.")
            continue
        log.append(f"Step 3: {ae} out of {seg}, {new_ae} in (direct evidence, P better {stats.prob_text(prob)}).")
        return trial, {"segment_id": seg, "drop": cell, "add_ae": new_ae, "add_probability": prob, "add_cell": new_cell}
    return None, None


ACCEPT = {
    "break a constraint": "a staffing rule would be broken (an AE would cover too few or too many segments, a segment would have too few AEs, or manager teams would be uneven)",
    "exceed the change limit": "more slot changes than the limit of {limit} would be needed at once",
    "overload the segment": "a segment would carry more open deals than its AEs can handle (above {over:.0%} of their usual load)",
}


def blocked_sentence(why, cfg):
    """A full sentence naming what a manager would have to accept for the removal to go ahead."""
    parts = [ACCEPT[w].format(limit=cfg["constraints"]["max_slot_changes_total"], over=cfg["capacity"]["over_load_ratio"]) for w in why]
    return "Removing this AE alone is not possible without a trade-off: " + " and ".join(parts) + ". A manager would have to accept that, or choose a different move."


def why_blocked(trial, current, manager_of, largest, cfg, load_ok):
    """Name what stops a trial map: a constraint, the change limit, or capacity."""
    why = []
    if check_constraints(trial, manager_of, largest, cfg):
        why.append("break a constraint")
    if not within_change_limits(current, trial, cfg):
        why.append("exceed the change limit")
    if load_ok is not None and not load_ok(trial):
        why.append("overload the segment")
    return why


def propose_map(analysis, current, manager_of, largest, cfg, load_ok=None):
    """The relocation rule, strongest drop first. It is NOT the default recommendation: the default is that no rep moves.
    It answers one question: does any relocation satisfy every constraint on its own?
    For each supported drop: (A) swap in the best direct-evidence replacement, else (B) drop outright
    when the segment keeps its capacity. Returns the map if applied, moves, unresolved drops, a log."""
    proposed = copy.deepcopy(current)
    moves, unresolved, log = [], [], []
    drops = drop_candidates(analysis, current, cfg)
    log.append("Step 1: %d covered cells clear the drop bar: %s" % (
        len(drops), ", ".join(f"{c['rep_id']}/{c['segment_id']} (P worse {stats.prob_text(c['p_below'])})" for c in drops) or "none"))
    ok = lambda trial: is_valid(trial, current, manager_of, largest, cfg, load_ok)
    for cell in drops:
        ae, seg = cell["rep_id"], cell["segment_id"]
        cands = add_candidates(analysis, proposed, seg, cfg)
        log.append(f"Step 2: {ae}/{seg}: {len(cands)} replacement(s) with direct evidence clear the bar: " +
                   (", ".join(f"{a} ({stats.prob_text(p)})" for p, a, _ in cands) or "none"))
        trial, move = swap_in_best_replacement(cell, proposed, cands, ok, log)
        if trial is not None:
            proposed = trial
            moves.append(move)
            continue
        trial = copy.deepcopy(proposed)
        trial[ae].discard(seg)
        if ok(trial):                                                   # Step B: outright drop
            proposed = trial
            moves.append({"segment_id": seg, "drop": cell, "add_ae": None, "add_probability": None, "add_cell": None})
            log.append(f"Step 4: {ae} leaves {seg} outright; the segment keeps enough capacity.")
        else:
            why = why_blocked(trial, current, manager_of, largest, cfg, load_ok)
            unresolved.append({"cell": cell, "reason": blocked_sentence(why, cfg), "why": why})
            log.append(f"Step 4: {ae}/{seg} unchanged: no valid move ({', '.join(why)}).")
    return {"proposed": proposed, "moves": moves, "unresolved": unresolved, "log": log,
            "changes": slot_changes(current, proposed)}


def no_change_cells(analysis, current, result, cfg):
    """Every covered cell the rule leaves alone, with the reason."""
    ev = cfg["evidence"]
    moved = {(m["drop"]["rep_id"], m["segment_id"]) for m in result["moves"]}
    unresolved = {(u["cell"]["rep_id"], u["cell"]["segment_id"]): u["reason"] for u in result["unresolved"]}
    out = []
    for (ae, s), c in sorted(analysis["cells"].items()):
        if s not in current.get(ae, set()) or (ae, s) in moved:
            continue
        if (ae, s) in unresolved:
            reason = unresolved[(ae, s)]
        elif c["closed"] < ev["min_deals_for_move"]:
            reason = "evidence too thin (%d closed deals, bar is %d)" % (c["closed"], ev["min_deals_for_move"])
        else:
            reason = "evidence not conclusive (P worse %s, P better %s)" % (stats.prob_text(c["p_below"]), stats.prob_text(c["p_above"]))
        out.append({"cell": c, "reason": reason})
    return out
