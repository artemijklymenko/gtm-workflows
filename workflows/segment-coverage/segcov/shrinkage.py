"""How strongly should rates be pulled toward the segment? A likelihood scan over the shrinkage strength k.
Each cell's wins are modelled as a draw from a Beta(k p, k (1 - p)) prior on the cell's true rate, where p is the rate
of the segment's other reps. The scan adds the log-likelihood over all cells for each k. A flat curve means the data
cannot say how far true rep-by-segment differences reach."""
import math


def log_beta(a, b):
    """Natural log of the Beta function."""
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def cell_log_likelihood(wins, n, p, k):
    """Log probability of the cell's wins given its prior: beta-binomial, without the binomial coefficient
    (it does not depend on k)."""
    a0, b0 = k * p, k * (1 - p)
    return log_beta(wins + a0, n - wins + b0) - log_beta(a0, b0)


def scan(analysis, grid):
    """Total log-likelihood of all cells with closed deals for each k, and the gap to the best k."""
    cells = [c for c in analysis["cells"].values() if c["closed"] > 0]
    rows = [{"k": k, "loglik": sum(cell_log_likelihood(c["wins"], c["closed"], c["segment_rate"], k) for c in cells)} for k in grid]
    best = max(r["loglik"] for r in rows)
    for r in rows:
        r["gap"] = best - r["loglik"]
    plausible = [r["k"] for r in rows if r["gap"] <= 2.0]      # within 2 log units of the best: roughly a 95 percent range
    return {"rows": rows, "cells": len(cells), "best_k": max(rows, key=lambda r: r["loglik"])["k"],
            "plausible_min": min(plausible), "plausible_max": max(plausible)}
