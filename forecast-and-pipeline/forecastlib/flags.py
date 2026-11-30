"""Risk flags on open deals that are in the forecast (Commit and Best Case due this quarter)."""
from datetime import timedelta

from .quarters import quarter_bounds, quarter_of

FLAG_NAMES = ("pushed", "stalled", "rep_record", "late_early_stage")


def flag_deal(item, quarter_end, push_count, is_stalled, rep_info, cfg_flags):
    """Names of the flags a single deal carries.

    pushed            pushed `pushed_count` or more times so far
    stalled           in its current stage longer than the stalled rule allows
    rep_record        the owner's calibration factor in this category is below the limit (real record, not a fallback)
    late_early_stage  expected to close in the last `late_weeks` weeks of the quarter while still in an early stage
    """
    flags = []
    if push_count >= cfg_flags["pushed_count"]:
        flags.append("pushed")
    if is_stalled:
        flags.append("stalled")
    if rep_info and not rep_info["fallback"] and rep_info["factor"] < cfg_flags["rep_factor_below"]:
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
        rep_info = weights["reps"].get((item["owner"], item["category"]))
        out[item["deal_id"]] = flag_deal(item, end, push_counts.get(item["deal_id"], 0),
                                         item["deal_id"] in stalled_ids, rep_info, cfg_flags)
    return out
