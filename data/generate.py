"""Build every Nethbrook table. Run from the repo root: python data/generate.py

Writes CSV files to data/out/ (or the folder given with --out). The seed is in
data/generator_config.yaml, so two runs give identical files.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from generator import accounts as accounts_mod          # noqa: E402
from generator import customers as customers_mod        # noqa: E402
from generator import deal_tables, deals as deals_mod   # noqa: E402
from generator import health, quotes, reference, solutions  # noqa: E402
from generator.common import load_context, write_csv    # noqa: E402

DEFAULT_OUT = Path(__file__).resolve().parent / "out"


def build_all(ctx, out_dir):
    """Run every step in order and write the CSV files. Returns {file name: row count}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}

    def save(name, columns, rows):
        write_csv(out_dir / f"{name}.csv", columns, rows)
        counts[name] = len(rows)

    save("reps", reference.REP_COLUMNS, reference.build_reps(ctx.company))
    save("segments", reference.SEGMENT_COLUMNS, reference.build_segments(ctx.company))
    save("products", reference.PRODUCT_COLUMNS, reference.build_products(ctx.company))

    accounts = accounts_mod.build_accounts(ctx)
    new_business = deals_mod.generate_new_business(ctx, accounts)
    customers = customers_mod.start_customers(ctx, new_business)
    customers_mod.assign_risk(ctx, customers)
    expansions = deals_mod.generate_expansions(ctx, customers)
    deals = new_business + expansions
    deal_tables.assign_ids(deals)

    save("accounts", accounts_mod.ACCOUNT_COLUMNS, accounts_mod.finish_accounts(ctx, accounts, deals))
    save("deals", deal_tables.DEAL_COLUMNS, deal_tables.deal_rows(ctx, deals))
    save("deal_stage_history", deal_tables.HISTORY_COLUMNS, deal_tables.history_rows(deals))
    save("deal_snapshots_weekly", deal_tables.SNAPSHOT_COLUMNS, deal_tables.snapshot_rows(ctx, deals))

    save("customers", customers_mod.CUSTOMER_COLUMNS, customers_mod.finalize_customers(ctx, customers, deals))
    save("customer_health_inputs_monthly", health.HEALTH_COLUMNS, health.build_health_rows(ctx, customers))
    save("solutions", solutions.SOLUTION_COLUMNS, solutions.build_solutions(ctx))
    save("solution_requests", solutions.REQUEST_COLUMNS, solutions.build_requests(ctx, customers))
    quote_rows, line_rows = quotes.build_quotes(ctx, deals)
    save("quotes", quotes.QUOTE_COLUMNS, quote_rows)
    save("quote_line_items", quotes.LINE_COLUMNS, line_rows)
    return counts


def main():
    parser = argparse.ArgumentParser(description="Generate the Nethbrook data set.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder")
    parser.add_argument("--seed", type=int, default=None, help="override the seed (for robustness checks only)")
    args = parser.parse_args()
    ctx = load_context()
    if args.seed is not None:
        ctx.cfg["seed"] = args.seed
    counts = build_all(ctx, args.out)
    for name, count in counts.items():
        print(f"{name}: {count} rows")


if __name__ == "__main__":
    main()
