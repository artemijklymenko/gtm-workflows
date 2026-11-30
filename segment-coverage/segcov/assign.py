"""Proposed coverage map: a plain greedy rule under stated constraints."""
import copy
from collections import defaultdict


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
    """AEs not covering the segment that clear the bar, direct evidence first (cell history),
    then inferred (rep-level index, higher bar). Each item is (kind, probability, rep_id, cell_or_none)."""
    ev = cfg["evidence"]
    out = []
    for ae in coverage:
        if segment in coverage[ae]:
            continue
        cell = analysis["cells"].get((ae, segment))
        if cell and cell["closed"] >= ev["min_deals_for_move"]:
            if cell["p_above"] >= ev["bar_probability"]:
                out.append(("direct", cell["p_above"], ae, cell))
            continue
        ri = analysis["rep_index"].get(ae)
        if ri and ri["closed"] >= ev["min_deals_for_move"] and ri["p_better"] >= ev["bar_probability_inferred"]:
            out.append(("inferred", ri["p_better"], ae, cell))
    return sorted(out, key=lambda x: (x[0] != "direct", -x[1]))


def exchange_segment(analysis, proposed, weak_ae, strong_ae, segment, cfg):
    """When the strong AE already covers the maximum number of segments, they hand one of their segments
    to the weak AE. Pick the one where the strong AE's evidence is least favourable, that the weak AE does not
    already cover, and where the weak AE's own cell is not a supported drop. None when no such segment exists."""
    ev = cfg["evidence"]
    options = []
    for s2 in proposed[strong_ae] - {segment} - proposed[weak_ae]:
        theirs = analysis["cells"].get((strong_ae, s2))
        weak_cell = analysis["cells"].get((weak_ae, s2))
        if weak_cell and weak_cell["closed"] >= ev["min_deals_for_move"] and weak_cell["p_below"] >= ev["bar_probability"]:
            continue
        options.append((theirs["p_above"] if theirs else 0.5, s2))
    return min(options)[1] if options else None


def propose_map(analysis, current, manager_of, largest, cfg, load_ok=None):
    """Greedy rule, strongest drop first. For each supported drop: (1) try the best replacement that clears the bar;
    (2) if that AE is full, let them hand a segment to the weak AE (an exchange); (3) if no replacement works,
    drop outright only when the segment keeps its capacity. Returns the proposed map, moves, unresolved drops, a log."""
    proposed = copy.deepcopy(current)
    moves, unresolved, log = [], [], []
    drops = drop_candidates(analysis, current, cfg)
    log.append("Step 1: %d covered cells clear the drop bar: %s" % (
        len(drops), ", ".join(f"{c['rep_id']}/{c['segment_id']} (P worse {c['p_below']:.0%})" for c in drops) or "none"))

    def valid(trial):
        return not check_constraints(trial, manager_of, largest, cfg) and within_change_limits(current, trial, cfg) \
            and (load_ok is None or load_ok(trial))

    for cell in drops:
        ae, seg = cell["rep_id"], cell["segment_id"]
        cands = add_candidates(analysis, proposed, seg, cfg)
        log.append(f"Step 2: {ae}/{seg}: {len(cands)} replacement(s) clear the bar: " +
                   (", ".join(f"{a} ({k}, {p:.0%})" for k, p, a, _ in cands) or "none"))
        done = False
        for kind, prob, new_ae, new_cell in cands:
            trial = copy.deepcopy(proposed)
            trial[ae].discard(seg)
            trial[new_ae].add(seg)
            handed = None
            if len(trial[new_ae]) > cfg["constraints"]["max_segments_per_ae"]:
                handed = exchange_segment(analysis, proposed, ae, new_ae, seg, cfg)
                if handed is None:
                    log.append(f"Step 3: {new_ae} into {seg}: AE is full and has nothing to hand over.")
                    continue
                trial[new_ae].discard(handed)
                trial[ae].add(handed)
            if not valid(trial):
                log.append(f"Step 3: {new_ae} into {seg} blocked: {check_constraints(trial, manager_of, largest, cfg) or 'change limit or load'}")
                continue
            proposed = trial
            moves.append({"segment_id": seg, "drop": cell, "add_ae": new_ae, "add_kind": kind,
                          "add_probability": prob, "add_cell": new_cell, "handed_segment": handed})
            log.append(f"Step 3: {ae} out of {seg}, {new_ae} in ({kind} evidence, P better {prob:.0%})" +
                       (f"; {new_ae} hands {handed} to {ae} so both keep their segment counts." if handed else "."))
            done = True
            break
        if done:
            continue
        trial = copy.deepcopy(proposed)
        trial[ae].discard(seg)
        if valid(trial):
            proposed = trial
            moves.append({"segment_id": seg, "drop": cell, "add_ae": None, "add_kind": None,
                          "add_probability": None, "add_cell": None, "handed_segment": None})
            log.append(f"Step 4: {ae} leaves {seg} outright; the segment keeps enough capacity.")
        else:
            why = []
            if check_constraints(trial, manager_of, largest, cfg):
                why.append("break a constraint")
            if not within_change_limits(current, trial, cfg):
                why.append("exceed the change limit")
            if load_ok is not None and not load_ok(trial):
                why.append("overload the segment")
            unresolved.append({"cell": cell, "reason": ("supported drop, but no replacement clears the bar and dropping outright would "
                                                        + " and ".join(why)) if not cands else
                               "supported drop, but the replacement was blocked by a constraint, the change limit or capacity"})
            log.append(f"Step 4: {ae}/{seg} unchanged: no valid move ({', '.join(why)}).")
    return {"proposed": proposed, "moves": moves, "unresolved": unresolved, "log": log,
            "changes": slot_changes(current, proposed)}


def no_change_cells(analysis, current, result, cfg):
    """Every covered cell the model leaves alone, with the reason."""
    ev = cfg["evidence"]
    moved = {(m["drop"]["rep_id"], m["segment_id"]) for m in result["moves"]}
    moved |= {(m["add_ae"], m["handed_segment"]) for m in result["moves"] if m["handed_segment"]}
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
            reason = "evidence not conclusive (P worse %.0f%%, P better %.0f%%)" % (100 * c["p_below"], 100 * c["p_above"])
        out.append({"cell": c, "reason": reason})
    return out
