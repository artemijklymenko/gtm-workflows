The full write-up behind the build's page: method, worked examples and every result.

# One set of funnel numbers, with one definition each

## What this does for a revenue team

Marketing, sales and finance often report three different win rates for the same quarter. The cause is definitions, not data: which deals count, from which date, and what "lost" means for a deal that is still open. This build writes one weekly funnel pack from a metric dictionary. Every metric has one definition, held in code. Every table reads from it, and a test fails if two tables disagree.

The pack holds back young cohorts, so last month's deals cannot drag the win rate down. It calls a change only when the sample supports it. Sales gets a funnel and a ranked list of leaks. Finance gets cost per won deal and payback. RevOps gets a dictionary both can sign.

## The workflow on one page

```mermaid
flowchart TD
  A["Deals, stage history,<br/>weekly snapshots"] --> B["Freshness check"]
  S["Monthly channel spend"] --> C["Row checks and quarantine"]
  B --> C
  C --> D["Maturity rule from<br/>observed cycle length"]
  D --> E["Metric dictionary:<br/>one function per metric"]
  E --> F["Funnel, cohorts,<br/>leaks, sources"]
  E --> G["Period changes with<br/>small-sample guard"]
  F --> H["Each figure registered once"]
  G --> H
  H --> I["Consistency checks"]
  I --> J["Weekly pack, charts,<br/>dictionary file"]
```

## See it run

The pack for Monday 2026-11-30 reads 597 new-business deals. The question is the win rate. A dashboard that looks at the newest creation months shows this, from the cohort table in `reports/FUNNEL_PACK_2026-11-30.md`:

```
| 2025-12 | 63 | *0.0%* | *0.0%* | *1.6%* | *1.6%* | *7.9%* | *9.5%* | *11.1%* | 11.1% | 12.7% | 12.7% | 12.7% | 12.7% |
| 2026-10 (not mature) | 33 | *0.0%* | *0.0%* |  |  |  |  |  |  |  |  |  |  |
```

The December cohort kept winning for about seven months. The October cohort has had two. The pack says so in words:

```
**Worked example.** The last three creation months (2026-09 to 2026-11) hold 111 deals and 2 have been won, so the figure a dashboard would show today is 1.8%. The mature months (2025-12 to 2026-04) give 39 of 348, which is 11.2%. The gap is 9.4 points, and it is only age: the same formula, applied to deals that have had time to close.
```

The change guard handles the second common mistake, a big move on a small sample. From the headline table:

```
| Average deal size | EUR 48,767 | EUR 24,341 | no clear change (only 18 deals in the smaller period, the minimum is 20) | 23 and 18 deals |
```

Average deal size doubled on paper. Eighteen won deals in the prior period cannot support a change, so the pack does not call one.

## Results on the test data

The data is synthetic (an invented company, Nethbrook). Figures are from the run in `reports/` and `notes/VALIDATION.md`.

- Maturity age is 207 days, read from the deals that have closed. Five creation months are mature (2025-12 to 2026-04): 348 deals, 39 won. Win rate by count is 11.2%. By value it is 7.6%.
- A naive report on the last three months shows 1.8%. Taking all twelve months shows 10.1% (60 of 597). Both mislead, in different ways, and the chart shows which months are still closing.
- Of the 9 headline rows that carry a change test, 8 moved by 10% or more. None cleared the guard, so the pack calls no change this week. The rows are not independent, so 8 is not 8 separate alarms. Replayed at earlier month ends, the guard does call changes on the volume rows (see `notes/VALIDATION.md`). Win rate, deal size and cycle length cannot be replayed without look-ahead, so the guard has not been shown to fire on them.
- The leak finder ranks Logistics Enterprise first end to end (2 of 53 won, 3.8%, against 12.5% for the rest, EUR 799,926 at stake). Cold outbound is second (6 of 146, 4.1%, against 16.3%). 80 step-level cells were too thin to rank.
- Inbound costs EUR 3,740 per won deal and pays back in 3.6 months. Outbound (EUR 38,120) and partner (EUR 14,195) rest on 4 won deals each and are marked thin. Spend is generated from deal volumes and covers channel cost only, so these levels show how the tables work and say nothing about real acquisition cost.
- All 5 planted spend problems were found. Skipped and backward stage moves are counted and shown: this data has 0 of each, and the tests plant them.

![Naive against matured win rate by creation month](../reports/charts/naive_vs_matured.png)

![Cohort heat table](../reports/charts/cohort_heat.png)

![Stage funnel](../reports/charts/stage_funnel.png)

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Metric dictionary | One entry and one function per metric, rendered as a page | `metrics.yaml`, `funnelpack/metrics.py`, `reports/METRIC_DICTIONARY.md` |
| Loaders | Check every row, quarantine bad ones with a reason | `funnelpack/load.py`, `funnelpack/spend.py` |
| Freshness check | Refuses to build on stale snapshots or a missing week | `funnelpack/freshness.py` |
| Maturity rule | Reads the age from observed cycle length | `funnelpack/maturity.py` |
| Funnel, cohorts, leaks, economics | Tables built only from the metric functions | `funnelpack/funnel.py`, `cohorts.py`, `leaks.py`, `economics.py` |
| Change guard | Sample size, threshold and noise test before a change is called | `funnelpack/guard.py`, `funnelpack/changes.py` |
| Figure registry and checks | Each figure once, repeats must match, totals must add up | `funnelpack/facts.py`, `funnelpack/checks.py` |
| Spend generator | Invented monthly spend with planted problems | `funnelpack/gen_spend.py`, `answer/` |
| Reconciliation | Compares one figure with two earlier builds | `funnelpack/validation.py`, `notes/VALIDATION.md` |

## Run it

```
pip install -r workflows/funnel-reporting/requirements.txt
python workflows/funnel-reporting/run.py
python -m pytest workflows/funnel-reporting -q
python workflows/funnel-reporting/run_sql.py 04_win_rate
```

The metric definitions also exist as SQL in `sql/`, one file per metric or small group. `run_sql.py` runs one file against the same data. Without a file name it lists them.

Terms are in the [glossary](../../../docs/GLOSSARY.md). Setup notes are in [RUNNING.md](../../../docs/RUNNING.md). The company is described in [company/README.md](../../../company/README.md). The design is in [DESIGN.md](../DESIGN.md).

## When it stops working

| Feed or write | How the build notices | What it does | Check first |
|---|---|---|---|
| Shared deal, history, rep or segment file missing or empty | File and column check on load | Stops with one plain line, writes no pack | Whether the export ran |
| A bad deal or history row (date, amount, stage, duplicate) | Row checks | Row goes to `out/quarantine.csv` with its reason, the pack shows the count | The reason column |
| Weekly snapshots old, or a Monday missing | Freshness check | Refuses to build and names the week | The snapshot job |
| Spend file missing | Load check | Pack builds without the economics section and says why | The spend export |
| A spend row missing, repeated with another value, negative or not a number | Spend checks | That source and month leave the economics and are listed | The listed source and month |
| Two tables disagree, or a total does not add up | Consistency checks | Pack is not written, the failing check is named | The check named in the message |

## The step to cut

Sales velocity. It rose 2.8-fold (EUR 22 to EUR 62 per day) between the two periods, yet none of its four inputs shows a called change. Win rate is held at one pooled figure for both periods. Average deal size and cycle length rest on 23 and 18 won deals, under the minimum of 20, so they are untested. Opportunities created show no clear change. Velocity is a product of four noisy figures, it carries no test of its own, and it moves more than any input. The pack gives no decision that depends on it, and that is a judgement from this pack, not a measured result. It is also a required metric, so it stays in the dictionary and is the first thing to drop from the weekly page.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- Only five creation months are mature, so period comparisons of win rate use two months against two months. Most win-rate changes cannot clear the guard at that size.
- The maturity age is read from deals that have closed. Open deals are missing from it, so it is biased low. The pack counts late wins to show the effect.
- Payback uses an assumed gross margin of 75%. Coverage carries this year's quota into next year. Both are assumptions.
- Spend is generated for this build. It is plausible against deal volumes and is not data from a ledger.
- Win rate here counts a deal that is still open as not won. Other builds use won over closed, and the reconciliation in `notes/VALIDATION.md` shows the bridge (15.0% against 11.2%).

## Decisions a team would need to make

1. The maturity percentile (90th here) and whether stale open deals should count as lost.
2. The change guard: at least 20 deals, at least a 10% move, and the noise test.
3. Whether the pack should compare win rate on mature months only, or also show a projection for young cohorts.
4. The gross margin used for payback, and whether payback should use annual or monthly figures.
5. Whether coverage looks at the next quarter or the current one.
6. Who owns each definition. The dictionary names a role for each.
7. The leak finder floors: at least 20 deals reaching a step and a gap of at least 5 points to the rest. Both are defaults, and a gap under 5 points on this sample size is noise.

## What broke while building it

- A separate review broke the build on purpose. A deals file with a missing column ended in a raw traceback from the spend generator, a deal created after the as-of date stopped the whole pack with an unclear message, and an amount of 1e12 went through unchecked. Each is now quarantined or named in plain words, with a test.
- The review found that the validation page said the leak finder was untouched by the planted-pattern notes, while the design page said the end-to-end table was added after reading them. The validation page now says the check is not blind.
- The velocity sentence called untested inputs "no clear change", and the guard sentence counted three dependent source mix rows and two rows on the same won deals as separate alarms. Both were reworded, and a replay at earlier month ends now shows the guard does fire on volume rows.
- The leak finder ranked a 2 point gap and a 1.9 point gap as leaks. A 5 point floor now removes them. "EUR at stake" at step level is now stated as open value that would move one step, not revenue.
- The economics table now says spend is channel cost only and generated from deal volumes. The doc tests had a list of real product names spelled out, which was removed.
