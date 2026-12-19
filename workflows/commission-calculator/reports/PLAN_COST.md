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

Each component was switched to a neutral setting and the whole run repeated. The euros it moved are divided by the number of plan parameters it has in `plan.yaml`. Clawback and large-deal review are not re-run. The clawback euros are the clawback lines. The large-deal review euros are the lines held for approval, which is a delay in payment and not a saving, so that row is not comparable with the others.

| Component | Plan parameters | Euros moved | Euros per parameter |
|---|---:|---:|---:|
| clawback | 2 | 2,023.26 | 1,011.63 |
| short term factor | 2 | 4,732.91 | 2,366.46 |
| sdr split and tail | 2 | 5,071.76 | 2,535.88 |
| base and tiers | 8 | 23,102.05 | 2,887.76 |
| expansion | 1 | 3,302.28 | 3,302.28 |
| ramp guarantee | 2 | 14,100.00 | 7,050.00 |
| multiyear bonus | 1 | 11,967.13 | 11,967.13 |
| sdr qualified | 1 | 31,425.00 | 31,425.00 |
| manager override | 1 | 49,341.10 | 49,341.10 |
| large deal review | 1 | 58,620.02 | 58,620.02 |
