# Changelog

- 2026-12-11: Design page written before any code.
- 2026-12-11: Config, input loader with quarantine of bad rows and clear errors for missing or malformed files.
- 2026-12-11: Baseline year (bookings, matured win rates, productivity per slot, shrunk quarter shares), capacity by month and hiring plan.
- 2026-12-11: Thin segments are blended toward the company figure but never credited above their own productivity, after the first version gave a four-deal segment a capacity of EUR 397k.
- 2026-12-11: Hires are capped by what a segment's account potential supports, after the first version planned seven hires and gave four of them empty territories.
- 2026-12-11: Account potential for prospects, customers and churned customers, and a rebalance that makes the best move first, gives new hires their books first and never moves an account twice.
- 2026-12-11: A recipient may not be pushed past its fair share plus tolerance, after one new hire was given 238 percent of its fair share.
- 2026-12-11: Quotas scaled to target plus over-assignment, band clamp that fixes the larger breach first, whole-euro rounding by largest remainder.
- 2026-12-11: Three scenarios, a nine-row sensitivity table and a comparison of the two refinements.
- 2026-12-11: CSV outputs, memo, assumptions page, checks page and three charts.
- 2026-12-11: Tests for config, input handling, baseline, capacity, territories, quotas, scenarios, end to end and answer isolation.
- 2026-12-11: README generated from the run so its numbers match the files. A plan that fails its own checks is not written.
- 2026-12-11: VALIDATION.md written after the planted-pattern notes were read once.
- 2026-12-11: Separate review. Bad input no longer ends in a traceback, an unusable AE row stops the run, absurd deal amounts are quarantined and the run prints the quarantine count.
- 2026-12-11: Separate review. Hires and shortfall shown for six support floors in the memo, the assumptions page and `out/support_floor.csv`.
- 2026-12-11: Separate review. Sensitivity table gains a column with the unclipped change in capacity.
- 2026-12-11: Separate review. Memo and README state potential against target, quota against capacity, the cap that was never reached, and the credit a dedicated hire receives.
