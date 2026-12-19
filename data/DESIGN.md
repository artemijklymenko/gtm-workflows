# Design: Nethbrook synthetic data

This file was written before the generator. It says what the data is for, what was chosen, what was left out and where synthetic data misleads.

## What the data is for

Several projects in this repo need the same company and the same numbers, so that they read as one system:

- forecast reports (forecast vs actual, slippage, rep forecast habits)
- customer health and a solution prioritiser
- a segment coverage model (which rep should sell into which segment)
- AI account scoring (which accounts look like past wins)
- quote approvals (which quotes need which approver)

One company, Nethbrook, and one generator. Every later project reads files from `data/out/`. Nothing is edited by hand. If a project needs a new column, the generator changes and the files are rebuilt.

The data has known behaviours planted in it on purpose. They are listed in `PLANTED_PATTERNS.md` with their true parameter values. A later analysis can be checked against that truth. The tests in `data/tests/` check that each pattern can be found again from the CSV files alone.

## Decisions

**One seed, one command.** The seed is in `data/generator_config.yaml`. `python data/generate.py` rebuilds every file and two runs give identical bytes. Each module draws from its own random stream (seed plus module name), so changing one module does not reshuffle the others.

**Two config files.** `company/company.yaml` holds company facts (prices, segments, team, stages). `data/generator_config.yaml` holds behaviour (win rates, cycle times, planted effects). The code holds no business numbers.

**Dates.** The window is 1 Dec 2025 to 30 Nov 2026. There are 52 weekly snapshots, on Mondays from 1 Dec 2025 to 23 Nov 2026. The "as of" state is 30 Nov 2026, held in `deals.csv` (the open pipeline). A 53rd Monday (30 Nov) would also fit inside the window, but the history is fixed at 52 snapshots, so the open pipeline file plays that role.

**A deal belongs to its first life cycle.** Each deal is simulated end to end: stage durations, expected-close pushes, outcome, then it is cut at 30 Nov 2026. Deals that would close after that date stay open. Open deals in the data are therefore a fair mix of healthy, slow and stalled deals.

**Pre-window history.** A pipeline that starts empty on 1 Dec 2025 would look wrong, and customers need history to churn. So three things start before the window:
1. Deals created from 1 Sep 2025 (a warm-up period) are kept if they were still open on 1 Dec 2025 or were won before it. Deals lost before 1 Dec 2025 are dropped.
2. About 30 "legacy" customers were won up to 36 months before the window. Each has one closed-won deal so that customers always match a won deal.
3. Account created dates can be older than the window.
This is the one place where "all dates inside the window" is not true. Tests check window rules for deal events that happen inside the window and check the pre-window rules separately.

**Deal amount is annual recurring value.** It is built from a product configuration (tier, seats, add-ons) priced from the price list, then a discount is taken off. One-time onboarding fees are not in the deal amount. They show up on quotes only. After the Proposal stage the amount and discount do not change. Before it, the amount is a rough estimate that moves.

**Prices.** Seat prices per seat per month: Team 14, Business 24, Enterprise 38. Add-ons: Advanced Analytics 6,000 a year, API Access 4,800 a year, Premium Support 3 per seat per month. Onboarding: 4,500 standard, 15,000 enterprise. These give quote annual list values that spread over the three bands (up to 20,000; 20,001 to 75,000; above 75,000). The tests check that each band holds a real share of quotes.

**Quotas.** AE quotas follow territory size: Enterprise-heavy AEs carry 650,000 to 900,000, SMB-heavy AEs carry 200,000 to 250,000. Team quota is 4.4 million EUR a year. They were set after a first run so that the team lands near 100 percent. Individual attainment varies a lot, on purpose.

**Seats come from the account.** Seats = field workers x a roll-out ratio that depends on size band (small firms buy for most of their field team, enterprises start with a slice), capped at 700 seats for a first deal. This ties firmographics to deal size and gives AI account scoring something to find.

**Rep fit is explicit.** Every AE has a win multiplier and a cycle multiplier for every segment, including segments they do not cover. About 10 percent of deals go to an "overflow" AE who does not cover the segment. This is what makes "the current assignment is not the best one" measurable.

**Forecast categories are set per stage, with rep habits.** For each deal and each stage, the category is drawn once from a table that depends on the rep's habit and on whether the deal will eventually win. A normal rep puts winners in Commit more often than losers. The over-committer puts almost everything late-stage in Commit. The sandbagger almost never uses Commit. This uses the future outcome to draw the category. That is how the generator creates a rep who is good or bad at calling deals. Analysts never see the outcome inside the category file.

**Closed lost deals use category "Closed".** The forecast categories are Pipeline, Best Case, Commit and Closed, with no "Omitted". So Closed means "no longer open". Use stage or outcome to separate won from lost.

**Customer health has raw inputs only.** No score is computed. Customers are drawn from four hidden profiles (healthy, growing, loud at-risk, quiet at-risk). The profile drives the raw inputs and the churn or downgrade outcome. The profile is not written to any file.

**Quotes are built from deals.** A quote reuses the deal's configuration, term and payment terms, so quote totals tie back to the deal amount. A minority of quotes get exceptions on purpose (see PLANTED_PATTERNS.md).

## What was left out, and why

- **Contacts, activities, emails, calls.** Not needed by the five projects. They would add files without adding decisions.
- **Multiple quote versions per deal.** One quote per deal keeps the quote-approval project simple. A real system has revisions.
- **Invoices and payments tables.** Late payment is a monthly input on the customer health table.
- **Churn reasons, competitors, campaigns, marketing attribution.** Out of scope.
- **Currency conversion.** Everything is EUR.
- **Rep ramp time and turnover.** All AEs are in seat for the whole window.
- **A health score or a priority score.** Later projects own those.

## Known weaknesses of synthetic data

- **Patterns are cleaner than real life.** Real data has dirty fields, duplicate accounts, edited history and politics. This data has noise but not mess.
- **The planted patterns are independent.** In a real company, a weak segment, a weak rep and a slow source overlap. Here each effect is set on its own and multiplied.
- **Small samples.** About 900 deals and 130 customers mean per-rep per-segment cells hold few deals. Tests use pooled comparisons for that reason. An analysis that slices too finely will find noise.
- **Churn is rare.** Only customers whose contract renews inside the window (and month-to-month customers) can churn. Expect about ten churn or downgrade events, not hundreds.
- **Forecast categories are drawn with knowledge of the outcome.** Real reps are wrong in less tidy ways.
- **Deal histories are smooth.** Stage changes only move forward. Real deals go back a stage, get reopened and get re-created.
- **Names are random word combinations.** Any match with a real company or person is chance.
