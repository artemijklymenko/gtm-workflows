"""Risk flags on open deals that are in the forecast (Commit and Best Case due this quarter)."""
from datetime import timedelta

from .quarters import quarter_bounds, quarter_of

DEAL_FLAGS = ("pushed", "stalled", "late_early_stage")
OWNER_FLAGS = ("rep_record",)
FLAG_NAMES = DEAL_FLAGS + OWNER_FLAGS


def flag_deal(item, quarter_end, push_count, is_stalled, owner_info, team_rate, cfg_flags):
    """Names of the flags a single deal carries.

    pushed            pushed `pushed_count` or more times so far            (deal-level)
    stalled           in its current stage longer than the stalled rule allows (deal-level)
    late_early_stage  expected to close in the last `late_weeks` weeks of the quarter while still in an early stage (deal-level)
    rep_record        owner record: the owner has at least `owner_record_min_deals` deals in this category on record
                      and their raw rate is below `owner_record_below_team_share` times the team's raw rate (owner-level)
    """
    flags = []
    if push_count >= cfg_flags["pushed_count"]:
        flags.append("pushed")
    if is_stalled:
        flags.append("stalled")
    if (owner_info and team_rate and owner_info["n"] >= cfg_flags["owner_record_min_deals"]
            and owner_info["rate"] < cfg_flags["owner_record_below_team_share"] * team_rate):
        flags.append("rep_record")
    window_start = quarter_end - timedelta(days=7 * cfg_flags["late_weeks"] - 1)
    if item["expected_close"] >= window_start and item["stage"] in cfg_flags["early_stages"]:
        flags.append("late_early_stage")
    return flags


def flags_for_snapshot(data, snapshot_date, due, push_counts, stalled_ids, weights, cfg_flags):
    """{deal_id: [flags]} for deals in `due` whose category is in the flagged categories."""
    _, end = quarter_bounds(*quarter_of(snapshot_date))
    out = {}
    for item in due:
        if item["category"] not in cfg_flags["categories"]:
            continue
        team = weights["team"]["all"][item["category"]]
        team_rate = team["wins"] / team["n"] if team["n"] else None
        out[item["deal_id"]] = flag_deal(item, end, push_counts.get(item["deal_id"], 0),
                                         item["deal_id"] in stalled_ids, weights["reps"].get((item["owner"], item["category"])),
                                         team_rate, cfg_flags)
    return out
