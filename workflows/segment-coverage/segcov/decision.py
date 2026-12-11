"""The recommendation itself: no rep moves by default, a segment-level action, a watch list, and an optional line.
Everything here is computed from the analysis. Nothing is written by hand."""
import datetime as dt
import math

from . import impact
from . import scorecard as scorecard_mod
from .stability import cell_call


def slot_arithmetic(dropped, added, current_total):
    """Dropped, added and unchanged slots, counted against today's map so the three always add up.
    unchanged = today's slots that stay; today's slots = dropped + unchanged."""
    return {"dropped": dropped, "added": added, "unchanged": current_total - dropped}


def slot_sentence(dropped, added, current_total):
    """'N dropped, N added, N unchanged'."""
    s = slot_arithmetic(dropped, added, current_total)
    return f"{s['dropped']} dropped, {s['added']} added, {s['unchanged']} unchanged"


def window_quarters(cfg):
    """Length of the analysis window in quarters (about 4)."""
    start = dt.date.fromisoformat(str(cfg["window_start"]))
    end = dt.date.fromisoformat(str(cfg["as_of"]))
    return ((end - start).days + 1) / 365.25 * 4


def cell_flow_per_quarter(analysis, current, segment, cfg):
    """Closed deals per quarter that one AE in the segment sees: the segment's closed deals split evenly among its AEs."""
    slots = sum(1 for segs in current.values() if segment in segs) or 1
    return analysis["segments"][segment]["closed"] / window_quarters(cfg) / slots


def deals_to_judge(cell, cfg):
    """Further closed in-segment deals needed before a flagged cell can be judged: the cell must reach the strong
    label and also see a fresh sample of its own, so the deals that raised the flag are not counted twice."""
    ev = cfg["evidence"]
    return max(ev["label_strong_min_deals"] - cell["closed"], cfg["watch"]["confirm_new_deals"])


def watch_list(analysis, current, cfg):
    """Every flagged cell (either direction) with the counter-evidence next to it: the same person's other cells,
    and how many more closed deals, and roughly how many quarters, before the cell can be judged."""
    out = []
    for key, c in analysis["cells"].items():
        call = cell_call(c, cfg)
        if call == "none":
            continue
        ae, seg = key
        others = sorted((o for (a, s), o in analysis["cells"].items() if a == ae and s != seg and o["closed"] > 0),
                        key=lambda o: -o["closed"])
        more = deals_to_judge(c, cfg)
        per_q = cell_flow_per_quarter(analysis, current, seg, cfg)
        out.append({"cell": c, "call": call, "probability": c["p_below"] if call == "below" else c["p_above"],
                    "other_cells": others, "more_deals": more, "deals_per_quarter": per_q,
                    "quarters": math.ceil(more / per_q) if per_q > 0 else None})
    return sorted(out, key=lambda w: (w["call"], -w["probability"]))


def replacement_history(analysis, current, segment, cfg):
    """AEs who do not cover the segment but have closed deals in it. Listed for managers with their counts;
    the model does not rank them, and thin cells are shown as thin."""
    need = cfg["watch"]["history_min_closed"]
    out = [c for (ae, s), c in analysis["cells"].items()
           if s == segment and segment not in current.get(ae, set()) and c["closed"] >= need]
    return sorted(out, key=lambda c: -c["closed"])


def optional_line(analysis, current, result, cfg):
    """For each removal-side flag: the cell, who has direct history in the segment, whether a relocation
    satisfies the constraints on its own, and the expected effect if the AE were replaced by an average one."""
    out = []
    moves = {(m["drop"]["rep_id"], m["segment_id"]): m for m in result["moves"]}
    blocked = {(u["cell"]["rep_id"], u["cell"]["segment_id"]): u["reason"] for u in result["unresolved"]}
    for w in watch_list(analysis, current, cfg):
        if w["call"] != "below":
            continue
        c = w["cell"]
        key = (c["rep_id"], c["segment_id"])
        out.append({"watch": w, "cell": c,
                    "candidates": replacement_history(analysis, current, c["segment_id"], cfg),
                    "relocation": moves.get(key), "blocked": blocked.get(key),
                    "impact": impact.replacement_impact(analysis, current, c, cfg)})
    return out


def capacity_targets(capacity_view, top=2):
    """Segments where open-deal demand is above capacity, largest gap first. Descriptive only."""
    short = [(s, v["ae_gap"]) for s, v in capacity_view.items() if v["ae_gap"] > 0]
    return sorted(short, key=lambda x: -x[1])[:top]


def cut_effect(current, segment, cfg):
    """What cutting a segment to the minimum would do to slots, counted from today's map.
    dropped = slots above the minimum. An AE who leaves must still cover the minimum number of segments, so a slot is
    added only when fewer AEs than the dropped slots have a spare segment (cover more than the minimum). Which AE leaves
    stays a manager decision; this is the least that has to be added."""
    c = cfg["constraints"]
    covering = sorted(ae for ae, segs in current.items() if segment in segs)
    to_aes = min(c["min_aes_per_segment"], len(covering))
    dropped = len(covering) - to_aes
    spare = [ae for ae in covering if len(current[ae]) > c["min_segments_per_ae"]]
    return {"from_aes": len(covering), "to_aes": to_aes, "dropped": dropped, "added": max(0, dropped - len(spare)),
            "spare_aes": spare, "covering": covering}


def segment_actions(scorecard, current, cfg, closed, capacity_view):
    """Segment-level findings. A sunset candidate goes from its AEs to the minimum a kept segment needs. A lead (close to the
    bar, not over it) is listed with the same evidence and a what-if, and nothing changes for it.
    Carries the evidence on 'bad segment or starved segment': conversion by source, loss reasons, who won,
    and the open pipeline weighted by a win-rate range."""
    out = []
    by_source = scorecard_mod.company_rate_by_source(closed)
    company_losses = scorecard_mod.loss_reasons(closed)
    for s, r in scorecard.items():
        if r["status"] not in ("sunset_candidate", "lead"):
            continue
        src = scorecard_mod.source_breakdown(closed, s, by_source)
        anomaly = max(src, key=lambda x: x["expected"] - x["wins"])
        won = [{"rep_id": d["owner_ae_id"], "amount": d["amount_eur"], "source": d["source"],
                "covers": s in current.get(d["owner_ae_id"], set())}
               for d in closed if d["segment_id"] == s and d["outcome"] == "won"]
        eff = cut_effect(current, s, cfg)
        act = r["status"] == "sunset_candidate"
        out.append({"segment_id": s, "status": r["status"], "acts": act, "from_aes": r["slots"],
                    "to_aes": eff["to_aes"] if act else r["slots"], "cut_to_aes": eff["to_aes"],
                    "dropped": eff["dropped"] if act else 0, "added": eff["added"] if act else 0,
                    "what_if": eff, "sources": src, "anomaly": anomaly,
                    "loss_reasons": scorecard_mod.loss_reasons(closed, s), "company_loss_reasons": company_losses,
                    "won": won, "open_deals": r["open_deals"], "open_pipeline": r["open_pipeline"],
                    "open_weighted": scorecard_mod.weighted_open_pipeline(r, (r["win_rate"], r["mix_expected_rate"])),
                    "capacity_targets": capacity_targets(capacity_view),
                    "deals_per_quarter": sum(d["segment_id"] == s for d in closed) / window_quarters(cfg),
                    "more_deals": cfg["watch"]["confirm_new_deals"]})
    return out


def build(analysis, current, result, scorecard, cfg, capacity_view):
    """The whole default recommendation."""
    actions = segment_actions(scorecard, current, cfg, analysis["closed"], capacity_view)
    total = sum(len(v) for v in current.values())
    dropped = sum(a["dropped"] for a in actions)
    added = sum(a["added"] for a in actions)
    return {"rep_moves": 0, "watch": watch_list(analysis, current, cfg), "optional": optional_line(analysis, current, result, cfg),
            "segment_actions": actions, "slots_total": total,
            "slots": slot_arithmetic(dropped, added, total)}
