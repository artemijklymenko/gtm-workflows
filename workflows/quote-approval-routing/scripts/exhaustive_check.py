"""Exhaustive check: run a large grid of generated quotes through the engine
and through the independent oracle, and compare the answers.

Usage (from the quote-approval-routing folder):
    python scripts/exhaustive_check.py

Prints totals and any mismatches. Exits with code 1 if there is any mismatch.
"""

import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))            # so "routing" can be imported
sys.path.insert(0, str(PROJECT / "tests"))  # so the oracle and the grid can be imported

from quote_grid import find_mismatches, generate_quotes

from routing import load_policy

MAX_MISMATCHES_SHOWN = 20


def main():
    started = time.time()
    quotes = generate_quotes(full=True)
    mismatches, outcome_counts = find_mismatches(quotes, load_policy())

    print(f"Quotes generated:  {len(quotes):,}")
    for outcome in ("auto_approved", "approval_required", "fix_and_resubmit", "deal_desk"):
        print(f"  {outcome:<18} {outcome_counts.get(outcome, 0):>7,}")
    print(f"Mismatches:        {len(mismatches):,}")
    print(f"Time:              {time.time() - started:.1f}s")

    for mismatch in mismatches[:MAX_MISMATCHES_SHOWN]:
        print(f"\nMISMATCH  {mismatch['quote_id']}")
        print(f"  engine: {mismatch['engine']}")
        print(f"  oracle: {mismatch['oracle']}")
    if len(mismatches) > MAX_MISMATCHES_SHOWN:
        print(f"\n... and {len(mismatches) - MAX_MISMATCHES_SHOWN:,} more")

    if mismatches:
        print("\nFAILED: the engine and the oracle disagree.")
        sys.exit(1)
    print("OK: the engine and the oracle agree on every quote.")


if __name__ == "__main__":
    main()
