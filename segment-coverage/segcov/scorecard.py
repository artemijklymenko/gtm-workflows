"""Segment scorecard, sunset candidates and costed alternatives."""
from collections import defaultdict

from . import stats
from .load import deals_in_scope


def slot_counts(coverage):
    """Coverage slots per segment: how many AEs cover it. coverage is rep_id -> set of segment ids."""
    out = defaultdict(int)
    for segs in coverage.values():
        for s in segs:
            out[s] += 1
    return dict(out)


def segment_scorecard(analysis, tables, cfg, coverage):
    """One row per segment with the measures the sunset rule needs, and a status.
    The win-rate test compares the segment with the rate its own source mix predicts (company rate x source factors),
    so a segment heavy in cold outbound is not called weak for that reason alone."""
    ev, sun = cfg["evidence"], cfg["sunset"]
    k = analysis["k"]
    closed = analysis["closed"]
    company = analysis["company_rate"]
    slots = slot_counts(coverage)
    total_slots = sum(slots.values())
    pipe, pipe_n = defaultdict(float), defaultdict(int)
    for d in analysis["pipeline_deals"]:
        pipe_n[d["segment_id"]] += 1
        pipe[d["segment_id"]] += analysis["first_amount"].get(d["deal_id"], d["amount_eur"])
    total_pipe = sum(pipe.values())
    total_pipe_n = sum(pipe_n.values())
    book, book_src = defaultdict(float), defaultdict(float)
    for d in closed:
        if d["outcome"] == "won":
            book[d["segment_id"]] += d["amount_eur"]
            book_src[(d["segment_id"], d["source"])] += d["amount_eur"]
    expansion = defaultdict(float)
    for d in deals_in_scope(tables["deals"], cfg, new_business_only=False):
        if d["source"] == "expansion" and d["outcome"] == "won":
            expansion[d["segment_id"]] += d["amount_eur"]
    open_amt = defaultdict(float)
    for d in analysis["pipeline_deals"]:
        if d["outcome"] == "open":
            open_amt[d["segment_id"]] += d["amount_eur"]
    total_book = sum(book.values())
    company_bps = total_book / total_slots

    rows = {}
    for s, info in analysis["segments"].items():
        seg_deals = [d for d in closed if d["segment_id"] == s]
        mix_expected = company * sum(analysis["source_factors"][d["source"]] for d in seg_deals) / len(seg_deals)
        a, b = stats.posterior_params(info["wins"], info["closed"], mix_expected, k)
        p_below = 1 - stats.prob_above(a, b, mix_expected)
        n_slots = slots.get(s, 0)
        bps = book[s] / n_slots if n_slots else 0.0
        ratio = bps / company_bps if company_bps else 0.0
        pipe_share = pipe[s] / total_pipe if total_pipe else 0.0
        slot_share = n_slots / total_slots if total_slots else 0.0
        pipe_ratio = pipe_share / slot_share if slot_share else 0.0
        count_share = pipe_n[s] / total_pipe_n if total_pipe_n else 0.0
        count_ratio = count_share / slot_share if slot_share else 0.0
        low_rate = p_below >= sun["win_rate_probability"]
        low_bookings = ratio < sun["bookings_per_slot_ratio"]
        low_pipe = count_ratio < sun["starved_pipeline_share_ratio"]
        if low_rate and low_bookings:
            status = "sunset_candidate"
        elif low_pipe and not low_rate:
            status = "starved"
        elif low_rate or low_bookings:
            status = "watch"
        else:
            status = "keep"
        rows[s] = {
            "segment_id": s, "closed": info["closed"], "wins": info["wins"], "win_rate": info["rate"],
            "mix_expected_rate": mix_expected, "p_below_company": p_below, "slots": n_slots, "slot_share": slot_share,
            "pipeline": pipe[s], "pipeline_share": pipe_share, "pipeline_ratio": pipe_ratio,
            "pipeline_deals": pipe_n[s], "deal_share": count_share, "deal_count_ratio": count_ratio,
            "pipeline_per_slot": pipe[s] / n_slots if n_slots else 0.0,
            "bookings": book[s], "bookings_per_slot": bps, "bookings_ratio": ratio,
            "company_bookings_per_slot": company_bps, "expansion_bookings": expansion[s],
            "open_pipeline": open_amt[s], "status": status,
            "bookings_inbound_partner": sum(book_src[(s, x)] for x in sun["alternative_inbound_sources"]),
        }
    return rows


def cost_alternatives(row):
    """Plain costing of the three options for a segment, from observed bookings.
    Assumes throughput proportional to AEs, which is pessimistic if AEs have spare capacity."""
    slots = row["slots"]
    full = {"option": "Full sunset", "bookings_forgone": row["bookings"], "slots_freed": slots,
            "open_pipeline_to_wind_down": row["open_pipeline"]}
    inbound_only = {"option": "Inbound and partner only", "bookings_forgone": row["bookings"] - row["bookings_inbound_partner"],
                    "slots_freed": max(0, slots - 1), "open_pipeline_to_wind_down": None}
    one_ae = {"option": "One AE instead of %d" % slots if slots > 1 else "Keep one AE",
              "bookings_forgone": row["bookings"] * (1 - 1 / slots) if slots > 1 else 0.0,
              "slots_freed": max(0, slots - 1), "open_pipeline_to_wind_down": None}
    reduced = {"option": "Reduce to 2 AEs (the minimum for a kept segment)",
               "bookings_forgone": row["bookings"] * (1 - 2 / slots) if slots > 2 else 0.0,
               "slots_freed": max(0, slots - 2), "open_pipeline_to_wind_down": None}
    return [full, inbound_only, one_ae, reduced]
