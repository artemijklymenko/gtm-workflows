"""Post-hoc validation helper, written AFTER reading data/PLANTED_PATTERNS.md.

Question: if the planted account-fit effects are real, what lift could a perfect scorer show in a
sample this size, and how noisy is a rubric derived from 200 deals?
Method: keep the real deals, accounts and segment win rates. Redraw each outcome with the planted
tooling and hiring odds multipliers applied (spec values copied from PLANTED_PATTERNS.md section 7),
scaled so each segment keeps its observed win rate. Repeat 2000 times.
Nothing here changes the rubric, the config or any shipped number.
Usage: python validation_power.py
"""
import math
import random
from acctscore.config import ROOT, load_config, REPO_ROOT
from acctscore.data import load_accounts, load_deals, training_deals
from acctscore.evaluate import auc, labels_for, time_split, tier_for
from acctscore.rubric import derive_points, segment_rates, tier_cutoffs

TOOLING = {"spreadsheets": 1.2, "legacy_scheduling_software": 1.1, "none": 0.9, "in_house_tool": 0.85, "competitor_tool": 0.75}
HIRING = {"yes": 1.3, "no": 1.0}
RUNS, SEED = 2000, 11


def multiplier(acct):
    """Planted account-fit odds multiplier for one account (tooling x hiring)."""
    return TOOLING[acct["current_tooling"]] * HIRING[acct["hiring_field_staff"]]


def simulate_outcomes(deals, accounts, rates, rng):
    """Redraw wins: p = segment rate x multiplier / mean multiplier of that segment's deals."""
    by_seg = {}
    for d in deals:
        by_seg.setdefault(d["segment_id"], []).append(multiplier(accounts[d["account_id"]]))
    mean_m = {s: sum(v) / len(v) for s, v in by_seg.items()}
    return [rng.random() < rates[d["segment_id"]] * multiplier(accounts[d["account_id"]]) / mean_m[d["segment_id"]] for d in deals]


def two_prop_z(a_w, a_n, c_w, c_n):
    """z score for tier A win rate minus tier C win rate."""
    if min(a_n, c_n) == 0:
        return 0.0
    p = (a_w + c_w) / (a_n + c_n)
    se = math.sqrt(p * (1 - p) * (1 / a_n + 1 / c_n))
    return 0.0 if se == 0 else (a_w / a_n - c_w / c_n) / se


def main():
    cfg = load_config()
    folder = (REPO_ROOT / cfg["data"]["folder"]).resolve()
    accounts = load_accounts(folder)
    deals = training_deals(load_deals(folder), cfg)
    train, test = time_split(deals, cfg["evaluation"]["cutoff_date"])
    labels, _ = labels_for(accounts, cfg, train)
    rates_obs = segment_rates([(d["segment_id"], None, d["outcome"] == "won") for d in deals])
    rc = cfg["rubric"]
    rng = random.Random(SEED)

    # A. Oracle: a scorer that knows the planted multipliers. Its A/C tiers use the same quantile rule.
    m_train = [math.log(multiplier(accounts[d["account_id"]])) for d in train]
    cut = tier_cutoffs(m_train, rc["tier_a_top_share"], rc["tier_c_bottom_share"])
    m_test = [math.log(multiplier(accounts[d["account_id"]])) for d in test]
    tiers = [tier_for(x, cut) for x in m_test]
    aucs, gaps, sig = [], [], 0
    for _ in range(RUNS):
        w = simulate_outcomes(test, accounts, rates_obs, rng)
        aucs.append(auc(m_test, w))
        aw = sum(1 for t, x in zip(tiers, w) if t == "A" and x); an = tiers.count("A")
        cw = sum(1 for t, x in zip(tiers, w) if t == "C" and x); cn = tiers.count("C")
        gaps.append(100 * (aw / an - cw / cn))
        sig += two_prop_z(aw, an, cw, cn) > 1.96
    q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]
    print(f"ORACLE on {len(test)} later deals (tier A n={an}, C n={cn}), {RUNS} simulations")
    print(f"  mean AUC {sum(aucs)/RUNS:.3f} (5th-95th pct {q(aucs,.05):.3f}-{q(aucs,.95):.3f})")
    print(f"  mean A-minus-C gap {sum(gaps)/RUNS:+.1f} pp (5th-95th pct {q(gaps,.05):+.1f} to {q(gaps,.95):+.1f})")
    print(f"  share of runs where A beats C with z>1.96: {100*sig/RUNS:.0f}%")
    print(f"  share of runs where the oracle AUC is below 0.5: {100*sum(a<0.5 for a in aucs)/RUNS:.0f}%")

    # B. Re-derive the rubric from noisy outcomes drawn with the planted effects, on the 200 training deals.
    keys = [("current_tooling", t) for t in TOOLING] + [("hiring_field_staff", "yes")]
    got = {k: [] for k in keys}
    for _ in range(RUNS):
        w = simulate_outcomes(train, accounts, rates_obs, rng)
        rates_sim = segment_rates([(d["segment_id"], None, x) for d, x in zip(train, w)])
        for attr in ("current_tooling", "hiring_field_staff"):
            rows = [(d["segment_id"], labels[d["account_id"]][attr], x) for d, x in zip(train, w)]
            pts = derive_points(rows, rates_sim, rc)
            for (a, v) in keys:
                if a == attr:
                    got[(a, v)].append(pts.get(v, {"points": 0})["points"])
    print(f"RUBRIC RE-DERIVED on {len(train)} training deals, {RUNS} simulations, points per value")
    for (a, v), xs in got.items():
        pos, neg = sum(x > 0 for x in xs) / RUNS, sum(x < 0 for x in xs) / RUNS
        print(f"  {a}={v}: mean {sum(xs)/RUNS:+.1f}, 5th-95th pct {q(xs,.05):+d} to {q(xs,.95):+d}, positive {100*pos:.0f}%, negative {100*neg:.0f}%, zero {100*(1-pos-neg):.0f}%")
    lg = got[("current_tooling", "legacy_scheduling_software")]
    print(f"  share of runs with legacy points <= -11 (as observed): {100*sum(x<=-11 for x in lg)/RUNS:.1f}%")

    # C. Observed effects on ALL 401 closed deals (diagnostic only, not used by the shipped rubric).
    print("OBSERVED on all closed deals (wins / expected wins at segment rate, n):")
    for attr in ("current_tooling", "hiring_field_staff"):
        rows = [(d["segment_id"], labels[d["account_id"]][attr], d["outcome"] == "won") for d in deals]
        for v, s in derive_points(rows, rates_obs, {**rc, "min_deals_per_value": 1}).items():
            print(f"  {attr}={v}: {s['wins']}/{s['expected_wins']}, n={s['n']}, ratio {s['wins']/max(s['expected_wins'],1e-9):.2f}")


if __name__ == "__main__":
    main()
