"""Segment scorecard, sunset candidates and costed alternatives."""
from collections import defaultdict

from . import mix, stats
from .load import deals_in_scope


def slot_counts(coverage):
    """Coverage slots per segment: how many AEs cover it. coverage is rep_id -> set of segment ids."""
    out = defaultdict(int)
    for segs in coverage.values():
        for s in segs:
            out[s] += 1
    return dict(out)


def mix_expected_sd(seg_deals, closed):
    """Standard error of the rate the segment's source mix predicts. That rate is the segment's source shares times
    the company win rate of each source, and each source rate rests on a finite number of closed deals."""
    by = {}
    for d in closed:
        n, w = by.get(d["source"], (0, 0))
        by[d["source"]] = (n + 1, w + (d["outcome"] == "won"))
    var = 0.0
    for src in {d["source"] for d in seg_deals}:
        share = sum(d["source"] == src for d in seg_deals) / len(seg_deals)
        n, w = by[src]
        rate = w / n
        var += share * share * rate * (1 - rate) / n
    return var ** 0.5


def segment_rate_tests(closed, k, company=None, factors=None):
    """The segment-level win-rate test, one entry per segment: the rate the segment's source mix predicts (company rate x source
    factors of its deals), its uncertainty, and P(the segment's true rate is below it). The segment's own wins are shrunk toward the
    predicted rate with strength k. Used by the scorecard and, on shuffled outcomes, by the segment bar selection."""
    company = mix.win_rate(closed) if company is None else company
    factors = mix.source_factors(closed) if factors is None else factors
    out = {}
    for s in sorted({d["segment_id"] for d in closed}):
        seg_deals = [d for d in closed if d["segment_id"] == s]
        wins = sum(d["outcome"] == "won" for d in seg_deals)
        expected = company * sum(factors[d["source"]] for d in seg_deals) / len(seg_deals)
        a, b = stats.posterior_params(wins, len(seg_deals), expected, k)
        sd = mix_expected_sd(seg_deals, closed)
        out[s] = {"closed": len(seg_deals), "wins": wins, "mix_expected": expected, "mix_expected_sd": sd,
                  "p_below": 1 - stats.prob_greater(a, b, *stats.beta_from_mean_sd(expected, sd)),
                  "p_below_fixed": 1 - stats.prob_above(a, b, expected)}
    return out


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
    won_n, book_cover, won_cover = defaultdict(int), defaultdict(float), defaultdict(int)
    for d in closed:
        if d["outcome"] == "won":
            book[d["segment_id"]] += d["amount_eur"]
            book_src[(d["segment_id"], d["source"])] += d["amount_eur"]
            won_n[d["segment_id"]] += 1
            if d["segment_id"] in coverage.get(d["owner_ae_id"], set()):
                book_cover[d["segment_id"]] += d["amount_eur"]
                won_cover[d["segment_id"]] += 1
    expansion = defaultdict(float)
    for d in deals_in_scope(tables["deals"], cfg, new_business_only=False):
        if d["source"] == "expansion" and d["outcome"] == "won":
            expansion[d["segment_id"]] += d["amount_eur"]
    open_amt, open_n = defaultdict(float), defaultdict(int)
    for d in analysis["pipeline_deals"]:
        if d["outcome"] == "open":
            open_amt[d["segment_id"]] += d["amount_eur"]
            open_n[d["segment_id"]] += 1
    total_book = sum(book.values())
    company_bps = total_book / total_slots

    tests = segment_rate_tests(closed, k, company, analysis["source_factors"])
    rows = {}
    for s, info in analysis["segments"].items():
        mix_expected, mix_sd = tests[s]["mix_expected"], tests[s]["mix_expected_sd"]
        p_below, p_below_fixed = tests[s]["p_below"], tests[s]["p_below_fixed"]
        n_slots = slots.get(s, 0)
        bps = book[s] / n_slots if n_slots else 0.0
        ratio = bps / company_bps if company_bps else 0.0
        pipe_share = pipe[s] / total_pipe if total_pipe else 0.0
        slot_share = n_slots / total_slots if total_slots else 0.0
        pipe_ratio = pipe_share / slot_share if slot_share else 0.0
        count_share = pipe_n[s] / total_pipe_n if total_pipe_n else 0.0
        count_ratio = count_share / slot_share if slot_share else 0.0
        low_rate = p_below >= sun["win_rate_probability"]
        lead = p_below >= sun["lead_probability"]
        low_bookings = ratio < sun["bookings_per_slot_ratio"]
        low_pipe = count_ratio < sun["starved_pipeline_share_ratio"]
        # Bookings per slot reflect deal size as much as skill, so it is never a trigger by itself: it is a second guard on a
        # segment that already fails the win-rate test, and a description everywhere else.
        if low_rate and low_bookings:
            status = "sunset_candidate"
        elif low_rate:
            status = "watch"                  # fails the win-rate test, bookings per slot are not low
        elif lead:
            status = "lead"                   # close to the bar: shown with its detail, never acted on
        elif low_pipe:
            status = "starved"
        else:
            status = "keep"
        rows[s] = {
            "segment_id": s, "closed": info["closed"], "wins": info["wins"], "win_rate": info["rate"],
            "mix_expected_rate": mix_expected, "mix_expected_sd": mix_sd, "p_below_company": p_below, "p_below_fixed_expected": p_below_fixed, "slots": n_slots, "slot_share": slot_share,
            "pipeline": pipe[s], "pipeline_share": pipe_share, "pipeline_ratio": pipe_ratio,
            "pipeline_deals": pipe_n[s], "deal_share": count_share, "deal_count_ratio": count_ratio,
            "pipeline_per_slot": pipe[s] / n_slots if n_slots else 0.0,
            "bookings": book[s], "won_deals": won_n[s], "bookings_by_covering": book_cover[s], "won_by_covering": won_cover[s],
            "open_deals": open_n[s], "bookings_per_slot": bps, "bookings_ratio": ratio,
            "company_bookings_per_slot": company_bps, "expansion_bookings": expansion[s],
            "open_pipeline": open_amt[s], "status": status,
            "bookings_inbound_partner": sum(book_src[(s, x)] for x in sun["alternative_inbound_sources"]),
        }
    return rows


def cost_alternatives(row):
    """Two options for a sunset candidate, costed from what covering AEs actually booked.
    Bookings won by an AE who does not cover the segment are not a cost of removing coverage, so they are shown apart.
    Throughput is assumed proportional to the number of covering AEs, which is pessimistic if AEs have spare capacity.
    Open deals finish with their owners in both options."""
    slots, floor = row["slots"], 2
    keep = min(slots, floor)
    return [{"option": "Full sunset", "slots_freed": slots, "bookings_at_stake": row["bookings_by_covering"],
             "won_at_stake": row["won_by_covering"]},
            {"option": "Reduce to %d AEs (the minimum for a kept segment)" % keep, "slots_freed": slots - keep,
             "bookings_at_stake": row["bookings_by_covering"] * (1 - keep / slots) if slots else 0.0,
             "won_at_stake": row["won_by_covering"]}]


def weighted_open_pipeline(row, rates):
    """Open pipeline at creation amount, weighted by a range of win rates. rates is (low, high)."""
    return tuple(row["open_pipeline"] * r for r in rates)


def source_breakdown(closed, segment, company_by_source):
    """Per source in one segment: closed deals, wins, and the wins expected at the company rate for that source."""
    out = []
    for src in sorted(company_by_source):
        ds = [d for d in closed if d["segment_id"] == segment and d["source"] == src]
        wins = sum(d["outcome"] == "won" for d in ds)
        out.append({"source": src, "closed": len(ds), "wins": wins, "company_rate": company_by_source[src],
                    "expected": len(ds) * company_by_source[src]})
    return out


def company_rate_by_source(closed):
    """Win rate of each source across all segments."""
    out = {}
    for src in {d["source"] for d in closed}:
        ds = [d for d in closed if d["source"] == src]
        out[src] = sum(d["outcome"] == "won" for d in ds) / len(ds)
    return out


def loss_reasons(closed, segment=None):
    """Count of each loss reason among lost deals, in one segment or in all of them."""
    out = defaultdict(int)
    for d in closed:
        if d["outcome"] == "lost" and (segment is None or d["segment_id"] == segment):
            out[d.get("loss_reason") or "not recorded"] += 1
    return dict(out)
