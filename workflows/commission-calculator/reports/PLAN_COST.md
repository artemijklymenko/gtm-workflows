# What the plan costs

The plan is an invented example, and the bookings are synthetic. The question is the one a finance leader asks before approving a plan: what share of bookings does it pay out, and how does that change if the team does better or worse?

## The curve

Two ways of moving attainment. In the first, every deal paid in the twelve months is scaled by the same factor, so the gaps between reps stay as they were. In the second, every AE is placed exactly on the level in every quarter. Cost is all commission lines divided by the scaled bookings. Fixed pay (Qualified payments, ramp top-ups) does not scale, which is why the cost share turns up again at the lowest levels.

![Cost as a share of bookings by team attainment](charts/cost_curve.png)

| Team attainment | Cost, actual spread | Cost, every rep level |
|---:|---:|---:|
| 40% | 8.38% | 7.41% |
| 50% | 8.21% | 6.93% |
| 60% | 8.29% | 7.10% |
| 70% | 8.40% | 7.26% |
| 80% | 8.51% | 7.38% |
| 90% | 8.63% | 7.49% |
| 100% | 8.78% | 7.56% |
| 110% | 8.94% | 7.76% |
| 120% | 9.09% | 7.96% |
| 130% | 9.24% | 8.17% |
| 140% | 9.38% | 8.42% |
| 150% | 9.49% | 8.64% |
| 160% | 9.60% | 8.83% |

## What the twelve months actually cost

The twelve months are the data window, December 2025 to November 2026. The company's fiscal year is the calendar year, so this is not a fiscal year.

- Team attainment: 110.9% of quota on 4,990,277.00 EUR of bookings from 138 paid deals.
- Commission, adjustments, disputes and clawbacks together: 446,547.38 EUR, which is 8.95% of bookings.

| Component | EUR |
|---|---:|
| Base rate and lower tiers | 173,682.27 |
| Accelerators | 159,925.16 |
| Bonuses (multi-year, Qualified, ramp) | 57,492.13 |
| Manager team rate | 49,321.78 |
| SDR share of sourced deals | 7,624.11 |
| Resolved disputes | 525.19 |
| Clawbacks | -2,023.26 |

![Payout by component](charts/payout_by_component.png)

## Which component moves the fewest euros

Each component was switched to a neutral setting and the whole run repeated. The euros it moved are divided by the number of plan parameters plus the number of tests that name it. Clawback and large-deal review are not re-run. Their euros are the clawback lines and the lines held for review.

| Component | Plan parameters | Tests naming it | Euros moved | Euros per parameter or test |
|---|---:|---:|---:|---:|
| clawback | 2 | 6 | 2,023.26 | 252.91 |
| sdr split and tail | 2 | 7 | 5,071.76 | 563.53 |
| base and tiers | 8 | 16 | 23,102.05 | 962.59 |
| short term factor | 2 | 1 | 4,732.91 | 1,577.64 |
| expansion | 1 | 1 | 3,302.28 | 1,651.14 |
| ramp guarantee | 2 | 5 | 14,100.00 | 2,014.29 |
| multiyear bonus | 1 | 1 | 11,967.13 | 5,983.56 |
| manager override | 1 | 6 | 49,341.10 | 7,048.73 |
| large deal review | 1 | 4 | 58,620.02 | 11,724.00 |
| sdr qualified | 1 | 1 | 31,425.00 | 15,712.50 |
