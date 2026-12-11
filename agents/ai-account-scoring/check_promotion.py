"""Check the promotion bar for the fit tier on a set of closed deals. Prints pass or fail per condition.

Usage:
  python check_promotion.py                    # the current later-deals set (closed on or after the evaluation cut-off)
  python check_promotion.py --from 2026-09-01  # deals closed on or after this date
  python check_promotion.py --save             # also write reports/PROMOTION_CHECK.txt
The tier is promoted only if every line says PASS. A pass here changes nothing by itself: making the
tier visible needs a code change that is not built. Exit code 1 if the bar is not met.
"""
import argparse
import sys

from acctscore.config import ROOT, load_config, REPO_ROOT
from acctscore.data import load_accounts, load_deals, training_deals
from acctscore.evaluate import tier_for
from acctscore.features import account_labels
from acctscore.promotion import auc_half_width, bar_passed, estimate_new_deals_needed, evaluate_promotion
from acctscore.rubric import load_rubric, score_from_points


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="since")
    ap.add_argument("--rubric")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args(argv)
    cfg = load_config()
    folder = (REPO_ROOT / cfg["data"]["folder"]).resolve()
    accounts = load_accounts(folder)
    rubric = load_rubric(a.rubric or ROOT / "rubric" / "rubric.yaml")
    labels = {k: account_labels(a, cfg, rubric["size_in_segment_cuts"]) for k, a in accounts.items()}   # the rubric's own cuts
    since = a.since or cfg["evaluation"]["cutoff_date"]
    deals = [d for d in training_deals(load_deals(folder), cfg) if d["close_date"] >= since]
    rates = rubric["segment_base_rates"]
    rows = []
    for d in deals:
        s = score_from_points(labels[d["account_id"]], rubric["attributes"])
        rows.append({"score": s, "tier": tier_for(s, rubric["tiers"]), "segment_score": rates.get(d["segment_id"], 0.0),
                     "won": d["outcome"] == "won", "close_date": d["close_date"]})
    res = evaluate_promotion(rows, rubric, cfg, rubric["derived_from"]["last_close_date"])
    lines = [f"Promotion check: {len(rows)} closed deals from {since}, {sum(r['won'] for r in rows)} won",
             f"Rubric derived from {rubric['derived_from']['deals']} deals closed through {rubric['derived_from']['last_close_date']}"]
    lines += [f"  {'PASS' if r['passed'] else 'FAIL'}  {r['name']}: {r['detail']}" for r in res]
    lines.append("RESULT: " + ("bar met" if bar_passed(res) else "bar NOT met. The tier stays in shadow mode."))
    hw = auc_half_width(rows, cfg)
    if hw:
        lines.append("")
        lines.append(f"Sample size, rough arithmetic from this run's AUC interval (half-width {hw:.3f} at {len(rows)} deals); "
                     "NOT simulated. Deals needed for the lower bound to just reach 0.5 if the true AUC were:")
        for t in (0.55, 0.56, 0.58, 0.60):
            lines.append(f"  AUC {t:.2f}: about {estimate_new_deals_needed(hw, len(rows), t)} new closed deals "
                         "(only about even odds of passing there; roughly double for good odds)")
        wr = sum(r["won"] for r in rows) / len(rows)
        lines.append(f"  At this set's win rate ({100 * wr:.1f}%), 600 deals is about {round(600 * wr)} wins.")
    text = "\n".join(lines)
    print(text)
    if a.save:
        (ROOT / "reports" / "PROMOTION_CHECK.txt").write_text(text + "\n")
    return 0 if bar_passed(res) else 1


if __name__ == "__main__":
    sys.exit(main())
