# Partner compliance audit: applications checked in minutes, and each month only the changed passages read

Nethbrook sells partly through about sixty resellers and implementation partners. This build checks a new partner's application against the onboarding requirements before Legal sees it. It then reads what partners publish about the product each month and reports rule breaks, with the quote as evidence, for a person to confirm. Nothing reaches a partner or an applicant until a named person approves the exact text.

## What this does

Part A reads an application's documents (registration extract, insurance, references, certificates) and lists what is missing or out of date. Part B compares each partner's pages with last month's, skips what did not change, and applies nine content rules to the rest. Rules that depend on outside state, such as the certification register, run on every page every month, because a certificate can lapse while the page stays the same. Findings carry a quote, a rule and a severity. A reviewer confirms or dismisses each one, and notices are drafted from the rulebook's own wording.

```mermaid
flowchart TD
  A[Application documents] --> B[Part A: dates, names, amounts]
  B --> C[Result and manager queue]
  D[Monthly page snapshots] --> E[Diff against last month]
  E --> F[Rules on changed passages]
  E --> G[Model step: judge passage]
  D --> S[State rules on every page]
  F --> H[Findings with quote]
  G --> H
  S --> H
  H --> Q[Reviewer confirms or dismisses]
  Q --> K[Notice from rulebook wording]
  C --> L{Person approves}
  K --> L
  L --> M[Send, then audit log]
```

## See it run

Everything below is pasted from files the run writes. The data is synthetic.

Month 2026-07, partner P-044, a payroll bureau in Belgium. Seven pages are published. Six did not change, so nothing on them was read. The services page changed in one passage (the other 6 of its 7 passages were skipped as unchanged), and that passage was sent to the model step:

```
F-3fa0a0afd1,2026-07,P-044,services,C02,high,new,no,2026-07,1,model,confirmed,,"Customers are guaranteed savings of at least EUR 50,000 in the first year."
```

The reviewer confirmed it, and the notice was drafted from the rulebook (`out/notices/2026-07/P-044.md`):

```
## 1. No guaranteed results (rule C02, severity high)
Page: services
Wording found: "Customers are guaranteed savings of at least EUR 50,000 in the first year."
Requested change: Remove the guarantee, or restate the figure as a typical result that varies by customer.
```

The same page also carries an older C04 finding (a product or tier name that does not match the published one), listed as persisting since 2026-06. The counts per page are in `out/pages/2026-07.csv`.

A case where nothing on the page changed: partner P-040, certification page. In 2026-09 the register shows the partner's certificate lapsed. The page still says "Partner P-040 is a Nethbrook Certified Partner." A page diff sees nothing, so the state rule C03 runs every month regardless:

```
F-bc558cb62a,2026-09,P-040,certification,C03,high,new,no,2026-09,1,rules,confirmed,,...
F-bc558cb62a,2026-10,P-040,certification,C03,high,persisting,yes,2026-09,2,rules,confirmed,,...
F-bc558cb62a,2026-11,P-040,certification,C03,high,resolved,no,2026-09,2,rules,confirmed,condition cleared,...
```

It was still open after two months, so it was escalated once (the `yes`). In 2026-11 the certificate was renewed and the finding closed itself.

## Results

All figures come from `reports/summary.json` and the reports beside it. The data is synthetic.

- Onboarding: 14 applications, 4 ready, 10 with named gaps. All 14 matched the planted state, with no false alarms and no misses.
- After the first month the diff skipped 97.0% of passages (8,863 of 9,136). The model step made 190 calls for 1,972 audited passages.
- Part B planted 62 violations. The mechanical rules found every one. The model-step rules found C02 at 0.914 recall and C06 at 0.862, and 2 violations were never detected.
- All four hidden-state lapses (three C03, one C07) were found in the month they lapsed, with no page change.
- 17 of 50 look-alike passages were raised to the reviewer. Both planted injection attempts were flagged.
- The rules baseline passed 78 of 120 eval cases (65.0%), below the 90% bar. This is a baseline, not a model score.

![Diff by month](reports/charts/diff_by_month.png)
![Findings by status](reports/charts/findings_by_status.png)
![Baseline precision and recall](reports/charts/baseline_precision_recall.png)

## Where the model is used, and where it is not

| Step | Model? | Why |
| --- | --- | --- |
| Reading dates, amounts, names in applications | No | Rules give the same answer every time and can be tested. |
| Diff, trivial-change skip, cue screen | No | Cheap, exact, measured against the change log. |
| Prices, names, retired terms and screenshots (C01, C04, C08) | No | Pattern checks against shared product data. |
| Certification, permissions, contact form and calculator statements (C03, C05, C07, C09) | No | Compared with outside state. |
| Judge passage: guarantees and claims of missing features (C02, C06) | Yes | Wording varies by language and phrasing. Output is a fixed schema, grounded in the quote. |
| Confirming a finding, sending a notice | No | A person approves. |

The offline run uses a rules baseline in place of the model. A live run is wired in `live/` and has not been run.

## Run it

```
python agents/partner-compliance-audit/run.py
python -m pytest agents/partner-compliance-audit -q
```

The run takes about ten seconds, uses no network and rebuilds every file byte for byte from the seed in `config.yaml`. The tests take about twenty seconds.

## When it stops working

| Symptom | Likely cause | Action |
| --- | --- | --- |
| A month's snapshot file is missing or has bad lines | Fetch failed upstream | The bad lines are quarantined and counted. Re-fetch that month. |
| Many pages show as changed | Site redesign or a new footer | Check `out/pages/<month>.csv`. Extend the trivial-change rule. |
| Model step returns nothing or breaks the schema | Outage or format drift | Passages are listed as not judged and sent to the reviewer. Nothing is dropped silently. |
| The same finding keeps returning | Dismissal not remembered | Check `out/state/` allow list. A changed passage is asked again by design. |
| Audit chain check fails | A log file was edited | Stop. Restore from version control and rerun. |
| Reference data (products, register) is stale | Upstream export late | State rules compare against old data. Refresh before the month is run. |

## The step to cut

The candidate is rule C08. It produced 2 of 73 distinct findings, both low severity, and none were ever escalated. Dropping it removes one rule and one section of the rulebook for almost no loss.

The allow list is the other candidate. It kept 17 items off the reviewer's desk: 15 in later months (11 of them one state rule repeating) and 2 in the same month, against 71 reviewer decisions. It also hid 1 real violation after a reviewer error. A team that would rather see repeats once should cut it.

## Limits

- The data is synthetic and the company is invented. No real-world result is claimed.
- No live run has been recorded. The wiring is in `live/`, with `run: false`.
- Baseline scores are not model scores. The baseline was written before the eval cases and not tuned afterwards.
- A real fetch adds robots rules, rate limits and pages that fail to load. None are modelled.
- The reviewer is simulated from an input file. A real reviewer disagrees more.
- Languages covered are English, German, Spanish and Italian.

## Decisions a team would need to make

- Who is the reviewer, and how many findings a month can that person handle?
- Is a high-severity finding still open after two months escalated to Legal or to the partner manager?
- Is the 90% bar on the eval set right, and who owns the case file?
- Should a dismissed passage stay dismissed until the text changes, or expire after a set time?
- Which notices can be sent in bulk after approval, and which always go one by one?

## What broke while building it

Filled in after the independent review.
