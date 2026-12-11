"""Build reports/RUBRIC_REPORT.md and its charts from the data and config.

Usage: python build_report.py
Every number in the report is computed here, in this run. Nothing is typed in by hand.
"""
import copy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                   # noqa: E402

from acctscore.config import ROOT, load_config, REPO_ROOT                    # noqa: E402
from acctscore.data import load_accounts, load_deals, training_deals  # noqa: E402
from acctscore.evaluate import (auc, labels_for, paired_auc_difference, permutation_pvalue, run_evaluation,   # noqa: E402
                                time_split, tier_for, within_segment_aucs)
from acctscore.rubric import score_from_points                    # noqa: E402

BLUE, ORANGE, GREY = "#0072B2", "#E69F00", "#767676"      # colourblind-safe (Okabe-Ito)
SENSITIVITY_CUTOFFS = ["2026-05-01", "2026-06-01", "2026-07-01", "2026-08-01", "2026-09-01"]


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def tier_cell(t):
    return f"{pct(t['rate'])} ({t['wins']}/{t['n']})" if t["n"] else "no deals"


def attribute_table(rubric):
    """Markdown: win rate and points per attribute value, from the training deals."""
    rows = ["| Attribute | Value | Deals | Wins | Win rate | Expected wins at segment rate | Points | Note |",
            "|---|---|---|---|---|---|---|---|"]
    for attr, vals in rubric["attributes"].items():
        for v, s in vals.items():
            rate = pct(s["wins"] / s["n"]) if s["n"] else "n/a"
            rows.append(f"| {attr} | {v} | {s['n']} | {s['wins']} | {rate} | {s['expected_wins']} | {s['points']:+d} | {s['note']} |")
    return "\n".join(rows)


def tooling_by_segment(train, labels):
    """Markdown: wins/deals for current_tooling inside each segment (training deals)."""
    segs = sorted({d["segment_id"] for d in train})
    tools = sorted({labels[d["account_id"]]["current_tooling"] for d in train})
    rows = ["| Tooling | " + " | ".join(segs) + " |", "|---|" + "---|" * len(segs)]
    for t in tools:
        cells = []
        for s in segs:
            ds = [d for d in train if d["segment_id"] == s and labels[d["account_id"]]["current_tooling"] == t]
            cells.append(f"{sum(d['outcome'] == 'won' for d in ds)}/{len(ds)}")
        rows.append(f"| {t} | " + " | ".join(cells) + " |")
    return "\n".join(rows)


def method_row(name, m):
    t = m["tiers"]
    lo, hi = m["boot"]["gap_ci"]
    alo, ahi = m["boot"]["auc_ci"]
    return (f"| {name} | {tier_cell(t['A'])} | {tier_cell(t['B'])} | {tier_cell(t['C'])} | "
            f"{m['gap_pp']:+.1f} ({lo:+.1f} to {hi:+.1f}) | {m['auc']:.2f} ({alo:.2f} to {ahi:.2f}) |")


def chart_tiers(res, path):
    """Win rate by tier on later deals: rubric vs segment-only."""
    fig, ax = plt.subplots(figsize=(7, 4.2))
    w = 0.38
    for i, (name, key, col) in enumerate((("Rubric", "rubric", BLUE), ("Segment only", "segment_only", ORANGE))):
        t = res["methods"][key]["tiers"]
        vals = [100 * (t[x]["rate"] or 0) for x in "ABC"]
        bars = ax.bar([j + (i - 0.5) * w for j in range(3)], vals, w, color=col, label=name)
        for b, x in zip(bars, "ABC"):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.5, f"n={t[x]['n']}", ha="center", fontsize=8)
    ax.axhline(100 * res["test_rate"], color=GREY, ls="--", lw=1, label=f"All later deals ({100 * res['test_rate']:.1f}%)")
    ax.set_xticks(range(3))
    ax.set_xticklabels(["Tier A", "Tier B", "Tier C"])
    ax.set_ylabel("Win rate on later deals (%)")
    ax.set_xlabel("Tier assigned before the deal closed")
    g = res["methods"]["rubric"]["gap_pp"]
    ax.set_title(f"Rubric tier A minus tier C on later deals: {g:+.1f} points (interval spans zero)"
                 if res["methods"]["rubric"]["boot"]["gap_ci"][0] < 0 < res["methods"]["rubric"]["boot"]["gap_ci"][1]
                 else f"Rubric tier A minus tier C on later deals: {g:+.1f} points", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def chart_auc(res, path):
    """AUC with 95% interval for each method; 0.5 means no better than chance."""
    fig, ax = plt.subplots(figsize=(7, 3.2))
    items = [("Rubric", res["methods"]["rubric"], BLUE), ("Segment only", res["methods"]["segment_only"], ORANGE)]
    for i, (name, m, col) in enumerate(items):
        lo, hi = m["boot"]["auc_ci"]
        ax.errorbar(m["auc"], i, xerr=[[m["auc"] - lo], [hi - m["auc"]]], fmt="o", color=col, capsize=4)
    ax.axvline(0.5, color=GREY, ls="--", lw=1)
    ax.text(0.5, 1.45, "no scoring = 0.5", ha="center", fontsize=8, color=GREY)
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([i[0] for i in items])
    ax.set_ylim(-0.5, 1.7)
    ax.set_xlabel("AUC on later deals: chance a won deal outscores a lost deal (95% interval)")
    all_span = all(m["boot"]["auc_ci"][0] <= 0.5 <= m["boot"]["auc_ci"][1] for _, m, _ in items)
    ax.set_title("Both scores are within noise of chance on later deals" if all_span
                 else "AUC on later deals (0.5 is chance)", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main():
    cfg = load_config()
    folder = (REPO_ROOT / cfg["data"]["folder"]).resolve()
    accounts = load_accounts(folder)
    deals = training_deals(load_deals(folder), cfg)
    cutoff = cfg["evaluation"]["cutoff_date"]
    train, test = time_split(deals, cutoff)
    labels, cuts = labels_for(accounts, cfg, train)       # size cuts from training accounts only
    res = run_evaluation(train, test, accounts, labels, cuts, cfg)
    rub = res["rubric"]
    (ROOT / "reports").mkdir(exist_ok=True)
    chart_tiers(res, ROOT / "reports" / "tiers_later_deals.png")
    chart_auc(res, ROOT / "reports" / "auc_later_deals.png")

    r, s = res["methods"]["rubric"], res["methods"]["segment_only"]
    tr_scores = [score_from_points(labels[d["account_id"]], rub["attributes"]) for d in train]
    in_sample_auc = auc(tr_scores, [int(d["outcome"] == "won") for d in train])
    tr_tiers = [tier_for(x, rub["tiers"]) for x in tr_scores]
    in_sample = {t: sum(1 for x, d in zip(tr_tiers, train) if x == t) for t in "ABC"}

    sens = ["| Cut-off | Train deals | Test deals | Rubric A minus C (pp) | Rubric AUC | Segment-only A minus C (pp) | Segment-only AUC |", "|---|---|---|---|---|---|---|"]
    for c in SENSITIVITY_CUTOFFS:
        c2 = copy.deepcopy(cfg)
        c2["evaluation"]["bootstrap_runs"] = 200
        tr, te = time_split(deals, c)
        lab_c, cuts_c = labels_for(accounts, cfg, tr)
        x = run_evaluation(tr, te, accounts, lab_c, cuts_c, c2)
        a, b = x["methods"]["rubric"], x["methods"]["segment_only"]
        f = lambda v: "n/a" if v is None else f"{v:+.1f}"
        sens.append(f"| {c} | {len(tr)} | {len(te)} | {f(a['gap_pp'])} | {a['auc']:.2f} | {f(b['gap_pp'])} | {b['auc']:.2f} |")

    lo, hi = r["boot"]["gap_ci"]
    within = "inside the noise" if lo < 0 < hi else "outside the noise"
    ao, ae = r["A_obs_vs_expected_in_segment"]
    co, ce = r["C_obs_vs_expected_in_segment"]
    so, se = s["A_obs_vs_expected_in_segment"]
    if lo < 0 < hi:
        verdict = "inconclusive, with the point estimate unfavourable: tier A won less often than tier C, but the interval for the gap includes zero, so a real lift or a real inversion cannot be ruled out."
    elif lo > 0:
        verdict = "tier A won more often than tier C and the interval excludes zero."
    else:
        verdict = "tier A won less often than tier C and the interval excludes zero."
    verdict += " The segment-only baseline " + ("had the higher AUC, but its own interval " + ("also includes 0.5" if s["boot"]["auc_ci"][0] <= 0.5 else "excludes 0.5") + "." if s["auc"] > r["auc"] else "did not do better.")
    rows_t = res["test_rows"]
    wins_t = [x["won"] for x in rows_t]
    pd = paired_auc_difference([x["segment_score"] for x in rows_t], [x["rubric_score"] for x in rows_t], wins_t, cfg["evaluation"]["bootstrap_runs"], cfg["evaluation"]["seed"])
    perm = permutation_pvalue([x["rubric_score"] for x in rows_t], wins_t, cfg["evaluation"]["permutation_runs"], cfg["evaluation"]["seed"])
    seg_aucs = within_segment_aucs([x["rubric_score"] for x in rows_t], wins_t, [x["segment"] for x in rows_t])
    seg_rows = ["| Segment | Later deals | Wins | Rubric AUC inside the segment |", "|---|---|---|---|"]
    for sg, v in seg_aucs.items():
        seg_rows.append(f"| {sg} | {v['n']} | {v['wins']} | {'n/a (no wins or no losses)' if v['auc'] is None else format(v['auc'], '.2f')} |")
    seg_top = sorted({x["segment"] for x in rows_t if x["segment_tier"] == "A"})
    seg_top_n = sum(1 for x in rows_t if x["segment_tier"] == "A")
    test_accts = {d["account_id"] for d in test}
    overlap = len(test_accts & {d["account_id"] for d in train})
    paired_note = ("includes zero" if pd["ci"][0] <= 0 <= pd["ci"][1] else "excludes zero")
    md = f"""# Rubric report

Generated by `build_report.py`. Every number below was computed in that run.

## What was measured
- Training history: closed new-business deals created in the data window. {len(deals)} deals, {sum(d['outcome']=='won' for d in deals)} won.
- Time split at **{cutoff}**: the rubric was derived on {res['n_train']} deals closed before it, and tested on the {res['n_test']} deals closed on or after it ({res['test_wins']} won, win rate {pct(res['test_rate'])}).
- Tiers: A = score of {rub['tiers']['A_min']} or more, C = score of {rub['tiers']['C_max']} or less, B between. Cut-offs come from training score quantiles ({int(100*cfg['rubric']['tier_a_top_share'])}% top, {int(100*cfg['rubric']['tier_c_bottom_share'])}% bottom).
- Training segment win rates: {', '.join(f'{k} {pct(v)}' for k, v in rub['segment_base_rates'].items())}. They differ a lot, which is why every attribute is compared with its own segment's rate.
- Win rate shift between periods: training {pct(rub['derived_from']['wins']/rub['derived_from']['deals'])} ({rub['derived_from']['wins']}/{rub['derived_from']['deals']}), later deals {pct(res['test_rate'])} ({res['test_wins']}/{res['n_test']}). AUC and tier comparisons inside the later period do not depend on the overall rate, so the shift does not affect them. A step that carried an expected number of wins over from training would be affected. No step in the code does: expected wins are used only inside training to set points, and the within-segment check above uses the later deals' own segment rates.

## Result on later deals

| Method | Tier A win rate | Tier B | Tier C | A minus C, pp (95% interval) | AUC (95% interval) |
|---|---|---|---|---|---|
{method_row('Rubric', r)}
{method_row('Segment only', s)}
| No scoring | {pct(res['test_rate'])} for every deal | | | 0.0 | 0.50 |

Reading, in plain words:
- Rubric: tier A won {pct(r['tiers']['A']['rate'])} of later deals and tier C won {pct(r['tiers']['C']['rate'])}. The gap is {r['gap_pp']:+.1f} points and the interval ({lo:+.1f} to {hi:+.1f}) is {within}. The AUC is {r['auc']:.2f}; 0.50 is chance.
- Within segment: tier A deals won {ao} against {ae} expected from their segments' later win rates. Tier C won {co} against {ce} expected.
- Segment only: tier A won {so} against {se} expected within segment, by construction (it only knows the segment). Its gap is {s['gap_pp']:+.1f} points (interval {s['boot']['gap_ci'][0]:+.1f} to {s['boot']['gap_ci'][1]:+.1f}).
- Verdict: {verdict} With {res['test_wins']} won deals in the test set, only a large effect could be detected.

### Further checks on the same later deals
- **Paired difference.** Segment-only AUC minus rubric AUC (positive means segment-only is higher): {pd['diff']:+.2f} (95% interval {pd['ci'][0]:+.2f} to {pd['ci'][1]:+.2f}, resampling the same deals for both scores). The interval {paired_note}. The baseline was chosen after the rubric result was seen, so this is a descriptive comparison, not a pre-planned test.
- **Permutation test for the rubric AUC.** Outcomes were shuffled {perm['runs']} times. {100 * perm['p_higher']:.0f}% of shuffles gave an AUC at least as high as the observed {perm['observed']:.2f} (one-sided p = {perm['p_higher']:.2f}, for "better than chance"). Two-sided p = {perm['p_two_sided']:.2f} for "different from chance in either direction". This is a weak test with {res['test_wins']} wins.
- **Inside segments.** The rubric's AUC within each segment, which removes the segment effect:

{chr(10).join(seg_rows)}

- **The segment-only baseline is not validated either.** Its tier A on later deals is made of one segment ({', '.join(seg_top)}, {seg_top_n} deals). It is a segment, not an account-fit score, its AUC interval ({s['boot']['auc_ci'][0]:.2f} to {s['boot']['auc_ci'][1]:.2f}) also {'includes' if s['boot']['auc_ci'][0] <= 0.5 else 'excludes'} 0.5, and it was chosen as a comparison after seeing the rubric result.
- **Some accounts are in both sets.** {overlap} of the {len(test_accts)} accounts with later deals also had a deal in the training set, so the later deals are not fully independent of training and the intervals above are slightly too narrow.

![Win rate by tier on later deals](tiers_later_deals.png)

![AUC on later deals](auc_later_deals.png)

## Does the result depend on the cut-off date?
The cut-off was set to 2026-07-01 before any result was seen. These rows show other cut-offs, all reported, none chosen. The rows are NESTED, not independent: each later set overlaps the others and each training set contains the earlier ones, so five rows are not five confirmations or five failures.

{chr(10).join(sens)}

## How much of the fit is just memory of the training deals?
On the {res['n_train']} training deals themselves the rubric has AUC {in_sample_auc:.2f} (tier counts A/B/C: {in_sample['A']}/{in_sample['B']}/{in_sample['C']}). On later deals it has {r['auc']:.2f}. The difference is what in-sample numbers overstate. Only the later-deal numbers should be quoted.

## Win rates by attribute value (training deals only)
Points come from wins against the wins expected at the segment's own rate. A value with fewer than {cfg['rubric']['min_deals_per_value']} deals gets 0 points.

{attribute_table(rub)}

## Inside segments: current tooling (wins/deals, training deals)
Shown for current tooling because it carries the largest points. Most cells have too few deals to read alone.

{tooling_by_segment(train, labels)}

## Limits
- **Snapshot attributes.** Account attributes here (tooling, field workers, sites, hiring) are a snapshot taken after the outcomes were known. In a real CRM, fields can be edited after a win or a loss (a rep records the tooling they learned during the sales cycle, or the headcount after the contract). A rubric trained on such fields can look better than it would on the values known at the time of scoring. Real use needs attribute values as they stood at scoring time, for example from field history.
- Size cut points are computed from the training accounts only.
- Segment base rates are measured on the training deals. A segment with no training wins gets a base rate of 0: {', '.join(k for k, v in rub['segment_base_rates'].items() if v == 0) or 'none here'}.
- {res['n_test']} later deals and {res['test_wins']} wins is a small sample. Win-rate differences of a few points cannot be confirmed.
- Closed deals only. Deals still open are excluded, and deals that closed recently may differ from deals that are still open.
- One deal per row. Some accounts have two or three deals, so rows are not fully independent.
"""
    (ROOT / "reports" / "RUBRIC_REPORT.md").write_text(md)
    print("report written;", f"rubric AUC later={r['auc']:.3f} gap={r['gap_pp']:+.1f}pp; segment-only AUC={s['auc']:.3f} gap={s['gap_pp']:+.1f}pp")


if __name__ == "__main__":
    main()
