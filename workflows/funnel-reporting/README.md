# Funnel reporting pack

*One set of funnel numbers, with one definition each*

**From my work.** I build the reporting that sales, marketing and customer success work from, in HubSpot, Looker Studio and Metabase on BigQuery.

## What this does for a revenue team

Marketing, sales and finance report three different win rates for the same quarter. The cause is definitions, not data: which deals count, from which date, and what "lost" means for a deal that is still open. This build writes one weekly funnel pack from a metric dictionary, with one definition per metric held in code. It holds back young cohorts and calls a change only when the sample supports it. Sales gets a funnel and ranked leaks, finance gets cost per won deal, RevOps a dictionary both can sign.

## In short

- Rule: a win rate uses only mature creation months, and a change is called only with at least 20 deals in each period, a move of at least 10% and a pass of the noise test.
- Boundary: the build reads deals, stage history, weekly snapshots and monthly channel spend. It writes a weekly pack, a metric dictionary and a list of quarantined rows, and nothing else.
- Decision for a team: the maturity percentile (90th here), the change guard thresholds, and who owns each definition.
- Result on the synthetic data: win rate on mature cohorts is 11.2% (39 of 348 deals), against 1.8% for the last three months read naively.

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

Each figure is registered once, and the pack is not written if two tables disagree.

## What it found

- Maturity age is 207 days, read from closed deals. Five creation months are mature (2025-12 to 2026-04): 348 deals, 39 won, so 11.2% by count and 7.6% by value. Taking all twelve months shows 10.1% (60 of 597), so both naive views mislead.
- Of the 9 headline rows with a change test, 8 moved by 10% or more and none cleared the guard, so no change is called this week. Win rate, deal size and cycle length cannot be replayed without look-ahead, so the guard has not been shown to fire on them.
- The leak finder ranks Logistics Enterprise first (2 of 53 won, 3.8%, against 12.5% for the rest, EUR 799,926 at stake). Cold outbound is second (6 of 146, 4.1%, against 16.3%).
- Inbound costs EUR 3,740 per won deal. Outbound (EUR 38,120) and partner (EUR 14,195) rest on 4 won deals each and are marked thin. All 5 planted spend problems were found.
- The metric definitions also exist as SQL in `sql/`: 17 of 17 metrics, tested to match the Python on the same data.

![Naive against matured win rate by creation month](reports/charts/naive_vs_matured.png)

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- Only five creation months are mature, so period comparisons of win rate use two months against two. Most win-rate changes cannot clear the guard at that size.
- The maturity age comes from closed deals only, so it is biased low. Win rate counts a deal still open as not won, so it is 11.2% here against 15.0% on a won-over-closed basis.
- Payback assumes a gross margin of 75%, and coverage carries this year's quota into next year. Spend is generated, covers channel cost only and is not ledger data.
- Sales velocity rose 2.8-fold (EUR 22 to EUR 62 per day) while none of its four inputs shows a called change. It carries no test of its own and is the first thing to drop from the weekly page.

## In a real stack

The deals, stage history and weekly snapshots would come from the deal object in the CRM (HubSpot or Salesforce), and monthly spend from a spend ledger kept by marketing or finance. Both would land in a data warehouse (BigQuery), where the metric definitions live as SQL (as in `sql/`) and feed a BI tool (Metabase or Looker Studio) for the weekly pack. Revenue operations would own the dictionary, with sales and finance signing each definition.

## Run it

```
python workflows/funnel-reporting/run.py
python -m pytest workflows/funnel-reporting -q
python workflows/funnel-reporting/run_sql.py 04_win_rate
```

A run rebuilds every output. The last line runs one SQL definition against the same data, and with no file name it lists them.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md): the reconciliation and the planted-problem checks
- [notes/CHANGELOG.md](notes/CHANGELOG.md): dated changes
- [sql/](sql/): the metric definitions as SQL, one file per metric or small group
- [reports/FUNNEL_PACK_2026-11-30.md](reports/FUNNEL_PACK_2026-11-30.md): the weekly pack
- [reports/METRIC_DICTIONARY.md](reports/METRIC_DICTIONARY.md): the dictionary
