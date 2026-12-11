# Validation against the planted patterns

The plan was designed and built without reading `data/PLANTED_PATTERNS.md`. After the build worked, the file was read once, to check whether anything planted distorts the baseline. The numbers below come from `python workflows/annual-sales-plan/validate.py`, which reads the shared CSVs and the plan's outputs and writes `reports/validation_numbers.csv`. It does not read the notes. Nothing in the plan was changed after reading them.

## What distorts the baseline, and what the plan does about it

**1. A weak segment (Healthcare Mid-Market).** The notes say it was planted with little pipeline and a very low win rate. The baseline shows 4 won deals against 126 in total. The plan already treats it as thin: its productivity is capped at its own raw figure, its target share is 1 percent, and no hire is planned there because one hire would add far less than the hire floor. The plan does not cut coverage. That is the segment coverage build's call and it left it as a lead.

**2. Old open deals that are probably stalled.** The notes say stalled deals rarely close and stay open. The plan's win rates use closed matured deals only, as the brief asked. 64 matured new-business deals are still open. Counting them as lost, the company rate would be 11.4 percent instead of 13.7 percent. That gap of 2.3 points is about the size of the "win rate down two points" scenario. The plan keeps the closed-only rate, so its potential scores and its win-rate-driven figures lean high. The scenario shows what a lower rate costs (shortfall EUR 1,679,330 instead of EUR 793,761).

**3. Rep and segment fit.** The notes say Pieter van Dalen is strong in Logistics Enterprise and Lucia Ferrer weak. He booked 52.1 percent of that segment's bookings last year and she 6.5 percent. The plan uses segment averages, so a new hire in that segment is credited with the average slot, which is not what he books. The rebalance moved 4 Logistics Enterprise accounts (EUR 211,533 of potential) from him to the new hire, because it balances potential and not skill. This is by design, and consistent with the segment coverage finding that the data supports no rep move on performance grounds. It means the plan may overstate what a new hire books from accounts taken from a strong rep. A VP who believes the fit is real should treat those four moves as the first to reverse.

**4. Overflow deals.** The notes say about a tenth of new deals go to an AE who does not cover the segment. By bookings, 20.8 percent of last year's bookings were closed by an AE outside the segment they cover. Segment productivity divides segment bookings by the covering slots, so the covering AEs are credited with that overflow. A hire who only sells in a covered segment would not see it. The plan does not adjust for this.

**5. Quarter-end slippage.** The notes say deals push at quarter ends. Only 13.8 percent of bookings closed in the last month of a quarter, against a third if spread evenly. The plan phases bookings by quarter and splits each quarter evenly across its months, so the monthly view hides this dip. Annual figures and quarter totals are not affected.

**6. Source effects.** Inbound wins far more than outbound. Productivity per slot blends all sources, so a change in the lead mix would move capacity. The plan does not model the mix.

## What was not found

Nothing in the notes bears on the territory potential score beyond what is listed above. The account-fit effects (tooling, hiring field staff) are not used by the score, and the notes say they are small.

## What the plan does not do

It does not correct the win rate for stalled deals, credit skill by rep, remove overflow from productivity or model monthly dips inside a quarter. Each of those would change the numbers, and the first two would lower capacity. They are named here so that a reader does not mistake the plan for having handled them.
