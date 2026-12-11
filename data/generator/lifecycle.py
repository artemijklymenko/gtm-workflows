"""Simulate one deal from creation to its end: stage times, expected-date pushes, outcome.

The deal is simulated in full. Anything after the end of the window is then cut off, so a
deal that would close later simply stays open.
"""

from .common import (
    SECONDS_PER_DAY,
    at_time,
    clamp,
    days,
    lognormal_around,
    next_quarter_start,
    odds_to_prob,
    prob_to_odds,
    quarter_end,
    weighted_choice,
)


def stage_names(ctx):
    names = [s["name"] for s in ctx.company["stages"]]
    return names[:-2], names[-2], names[-1]     # open stages, won stage, lost stage


def ae_skill(ctx, ae_id, segment_id):
    skills = ctx.cfg["ae_skill"]
    return skills["overrides"].get(ae_id, {}).get(segment_id, skills["default"])


def simulate_deal(ctx, rng, deal, forced_win=None, fixed_end=None, latest_win_end=None):
    """Fill in deal['history'], pushes, categories and outcome.

    forced_win: True or False to decide the outcome, None to draw it.
    fixed_end: a datetime. The deal is built backwards so it ends exactly there (legacy customers).
    latest_win_end: if a win would end after this, the deal is lost instead (expansion after churn).
    """
    open_stages, won_stage, lost_stage = stage_names(ctx)
    stalled, stall_index = draw_stall(ctx, rng, deal, open_stages, forced_win)
    durations, stall_extra = sample_durations(ctx, rng, deal, stalled, stall_index, open_stages)
    if fixed_end is not None:
        deal["created"] = fixed_end - days(sum(durations))
    created = deal["created"]
    t_full = created + days(sum(durations))

    if fixed_end is None:
        expected_start, pushes, t_real = plan_expected_dates(ctx, rng, deal, created, t_full, stall_extra)
    else:
        expected_start, pushes, t_real = fixed_end.date(), [], t_full
    durations[-1] += max(0.0, (t_real - t_full).total_seconds() / SECONDS_PER_DAY)   # real slips land in the last stage

    if forced_win is None:
        late = sum(1 for _, _, kind in pushes if kind == "late")
        will_win = rng.random() < win_probability(ctx, deal, len(pushes) - late, late, stalled)
    else:
        will_win = forced_win
    if will_win and latest_win_end is not None and created + days(sum(durations)) > latest_win_end:
        will_win = False

    if will_win:
        used = durations
        end_dt = created + days(sum(used))
    else:
        used, end_dt = lost_timeline(ctx, rng, deal, durations, pushes, stalled, stall_index, created)

    deal.update({
        "stalled": stalled, "will_win": will_win, "expected_start": expected_start, "pushes": pushes,
        "full_end": end_dt,
    })
    build_history(ctx, rng, deal, used, end_dt, will_win, open_stages, won_stage, lost_stage)
    return deal


# ---------- durations and stalls ----------

def draw_stall(ctx, rng, deal, open_stages, forced_win):
    stall = ctx.cfg["stall"]
    if deal["source"] == "expansion" or forced_win is True or rng.random() >= stall["rate"]:
        return False, None
    stage = weighted_choice(rng, stall["stage_weights"])
    return True, open_stages.index(stage)


def sample_durations(ctx, rng, deal, stalled, stall_index, open_stages):
    timing = ctx.cfg["stage_timing"]
    factor = timing["size_band_factor"][deal["size_band"]] * timing["source_factor"][deal["source"]]
    if deal["source"] != "expansion":
        factor *= ae_skill(ctx, deal["owner_id"], deal["segment_id"])["cycle"]
    result = []
    for stage in open_stages:
        median = timing["median_days"][stage] * factor
        result.append(max(timing["min_days"], lognormal_around(rng, median, timing["sigma"])))
    extra = 0.0
    if stalled:
        usual = result[stall_index]
        result[stall_index] = usual * rng.uniform(*ctx.cfg["stall"]["multiplier"])
        extra = result[stall_index] - usual
    return result, extra


# ---------- expected close date and pushes ----------

def plan_expected_dates(ctx, rng, deal, created, t_full, stall_extra):
    """The rep's first expected close date, and every later push.

    Returns (first expected date, [(when the push was entered, new date, kind)], the true end time).
    Quarter-end pushes and real slips move the true end. "Late" pushes only catch the rep up.
    """
    sl = ctx.cfg["slippage"]
    factor_range = ctx.cfg["forecast_behaviour"]["ae_estimate_factor"].get(deal["owner_id"], sl["initial_estimate_factor"])
    span = (t_full - created).total_seconds() / SECONDS_PER_DAY - stall_extra      # the rep does not plan for a stall
    first = created.date() + days(max(sl["min_expected_days"], round(span * rng.uniform(*factor_range))))
    expected, t_real, pushes = first, t_full, []
    last_push_day = created.date()

    while len(pushes) < sl["max_pushes"]:
        late = (t_real.date() - expected).days > sl["grace_days"]
        reality_not_earlier = expected <= t_real.date() + days(sl["grace_days"])
        in_quarter_end = (quarter_end(expected) - expected).days <= sl["qe_window_days"]
        if late and rng.random() < sl["p_push_when_late"]:
            kind = "late"
        elif reality_not_earlier and in_quarter_end and rng.random() < sl["p_push_qe"]:
            kind = "quarter_end"
        elif reality_not_earlier and rng.random() < sl["p_push_base"]:
            kind = "base"
        else:
            break

        if kind == "late":
            new_date = max(t_real.date() + days(round(rng.uniform(*sl["late_new_date_offset_days"]))),
                           expected + days(sl["late_push_min_days"]))
        elif kind == "quarter_end":
            new_date = next_quarter_start(expected) + days(round(rng.uniform(*sl["qe_shift_days"])))
        else:
            new_date = expected + days(round(rng.uniform(*sl["base_shift_days"])))

        push_day = expected - days(round(rng.uniform(*sl["push_recorded_days_before"])))
        push_day = min(push_day, t_real.date() - days(1))
        push_day = max(push_day, last_push_day + days(1), created.date() + days(1))
        push_dt = at_time(push_day, rng, ctx.cfg)
        if kind != "late":
            t_real = max(t_real, at_time(new_date, rng, ctx.cfg) + days(rng.uniform(*sl["real_slip_jitter_days"])))
        t_real = max(t_real, push_dt + days(1))
        pushes.append((push_dt, new_date, kind))
        expected, last_push_day = new_date, push_day
    return first, pushes, t_real


# ---------- outcome ----------

def win_probability(ctx, deal, slips, late_pushes, stalled):
    wm = ctx.cfg["win_model"]
    if deal["source"] == "expansion":
        odds = prob_to_odds(wm["expansion_win_rate"])
    else:
        odds = prob_to_odds(wm["base_win_rate"][deal["segment_id"]])
        odds *= wm["source_odds"][deal["source"]]
        odds *= ae_skill(ctx, deal["owner_id"], deal["segment_id"])["win"]
        odds *= deal["fit_odds"]
    odds *= wm["odds_per_push"] ** slips * wm["odds_per_late_push"] ** late_pushes
    if stalled:
        odds *= wm["stalled_odds"]
    low, high = wm["win_prob_bounds"]
    return clamp(odds_to_prob(odds), low, high)


def lost_timeline(ctx, rng, deal, durations, pushes, stalled, stall_index, created):
    """Pick the stage where a lost deal dies, and when. Returns (stage durations used, end time)."""
    timing = ctx.cfg["stage_timing"]
    sl = ctx.cfg["slippage"]
    if stalled:
        last = stall_index
    else:
        weights = timing["loss_stage_weights"][deal["source"]]
        last = rng.choices(range(len(weights)), weights=weights)[0]
    if pushes:
        # a deal that was pushed lives at least until its last push
        elapsed = (pushes[-1][0] - created).total_seconds() / SECONDS_PER_DAY
        last = max(last, stage_index_at(durations, elapsed))

    start_of_last = sum(durations[:last])
    in_stage = durations[last] if stalled else durations[last] * rng.uniform(*timing["loss_time_in_stage"])
    end_days = start_of_last + in_stage
    if pushes:
        after_push = (pushes[-1][0] - created).total_seconds() / SECONDS_PER_DAY + rng.uniform(*sl["gap_after_last_push_days"])
        end_days = max(end_days, after_push)
    used = list(durations[:last]) + [max(timing["min_days"], end_days - start_of_last)]
    return used, created + days(sum(used))


def stage_index_at(durations, elapsed_days):
    total = 0.0
    for index, length in enumerate(durations):
        total += length
        if elapsed_days < total:
            return index
    return len(durations) - 1


# ---------- history ----------

def build_history(ctx, rng, deal, used, end_dt, will_win, open_stages, won_stage, lost_stage):
    """Stage rows with times and amounts, cut at the end of the window."""
    created = deal["created"]
    amounts = ctx.cfg["amounts"]
    quote_index = open_stages.index(ctx.cfg["quotes"]["min_stage"])
    rows, cumulative = [], 0.0
    for index, length in enumerate(used):
        if index < quote_index:
            amount = rounded(deal["amount"] * rng.uniform(*amounts["early_stage_factor"]), amounts["rounding"])
        else:
            amount = deal["amount"]
        rows.append({"stage": open_stages[index], "changed_at": created + days(cumulative), "amount": amount})
        cumulative += length
    rows.append({"stage": won_stage if will_win else lost_stage, "changed_at": created + days(cumulative),
                 "amount": deal["amount"] if len(used) > quote_index else rows[-1]["amount"]})
    rows = [{**r, "changed_at": r["changed_at"].replace(microsecond=0)} for r in rows]

    deal["categories"] = {
        stage: draw_category(rng, ctx.cfg["forecast_behaviour"], deal, stage)
        for stage in [r["stage"] for r in rows if r["stage"] in open_stages]
    }
    deal["history"] = [r for r in rows if r["changed_at"] < ctx.asof_end]
    last_stage = deal["history"][-1]["stage"]
    if last_stage == won_stage:
        deal["outcome"] = "won"
    elif last_stage == lost_stage:
        deal["outcome"] = "lost"
    else:
        deal["outcome"] = "open"
    deal["end_dt"] = deal["history"][-1]["changed_at"] if deal["outcome"] != "open" else None
    deal["loss_reason"] = None
    if deal["outcome"] == "lost":
        timing = ctx.cfg["stage_timing"]
        deal["loss_reason"] = (timing["stalled_loss_reason"] if deal["stalled"]
                               else weighted_choice(rng, timing["loss_reasons"]))
    deal["amount_now"] = deal["history"][-1]["amount"]


def rounded(value, step):
    return int(round(value / step) * step)


def draw_category(rng, behaviour, deal, stage):
    """Forecast category for this deal in this stage, shaped by the rep's habit."""
    profile = behaviour["ae_profile"].get(deal["owner_id"], "default")
    stage_table = behaviour["profiles"][profile].get(stage)
    if stage_table is None:
        return "Pipeline"
    chances = stage_table["win" if deal["will_win"] else "lose"]
    draw = rng.random()
    commit = chances.get("Commit", 0.0)
    if draw < commit:
        return "Commit"
    if draw < commit + chances.get("Best Case", 0.0):
        return "Best Case"
    return "Pipeline"
