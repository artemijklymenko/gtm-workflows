# From closed-won to issued invoice, built to survive the integration breaking

## What this does for a revenue team

At Nethbrook (fictional, EUR) a deal closes in the CRM and, later, someone in Finance types an invoice by hand. This build replaces the typing with a pipeline of five parts. A check at close tests that the deal has what an invoice needs (the readiness gate). An invoice builder works out the invoices. A sender hands them to finance and retries after failures: each invoice carries a label (an idempotency key) that lets finance recognise a repeat of the same invoice, and invoices that could not be sent wait in a holding list for a person (the dead-letter queue). A daily comparison of what should have been invoiced with what finance has (the reconciliation) finds missing and duplicate invoices, and invoices that differ from what the builder expected. A monitor raises an alert when invoices queue up or sends fail.

In the design, sales ops gets a list of what to fix before a deal can be billed, and finance gets invoices it did not have to type. The build is tested by breaking the link on purpose. What to do when the invoice sync stops: [`reports/RUNBOOK.md`](reports/RUNBOOK.md).

## Limits

- Synthetic data on an invented company. Nothing here is a real-world result, and nothing claims time saved.
- The faults and gaps were injected by the same build that detects them, so catching them shows the code agrees with its own test data, not that it would catch real problems.
- The finance system is a small stand-in file with a fault injector, not a model of any real product. No CRM is connected and nothing touches the network. Tax is simplified: one placeholder VAT rate per country. This is not tax advice and not a compliant invoicing system.
- The thresholds and policy choices are defaults for an invented company. The decisions a real team would have to make are listed at the end. How the checks were built, and what they cannot show, is in [`VALIDATION.md`](VALIDATION.md) and in the top-level README section [What this is and is not](../../README.md#what-this-is-and-is-not).
- Terms are explained in the [glossary](../../docs/GLOSSARY.md).

## The workflow on one page

```mermaid
flowchart TD
    A["Deal closed won in CRM"] --> B["Readiness gate at close"]
    B -->|"every check passes"| C["Invoice builder: schedule from quote lines"]
    B -->|"one or more checks fail"| F["Fix queue: one row per failure, with an owner role"]
    F -->|"owner corrects the record"| B
    C --> D["Send queue: one item per invoice, one idempotency key each"]
    D --> E["Sender: bounded retries with backoff"]
    E -->|"created, or found by key after a lost response"| G["Finance system: invoice issued"]
    E -->|"rejected, or retries used up"| H["Dead-letter queue: named, with a reason"]
    H -->|"daily redrive, lookup by key first"| E
    G --> R["Daily reconciliation: CRM against finance"]
    R --> X["Findings: missing, duplicate, amount, customer, no deal"]
    E --> M["Monitor: queue age and error rate"]
    R --> M2["Monitor: reconciliation gap"]
    M --> AL["Alert and runbook"]
    M2 --> AL
```

## What it found

- In the one outage tested, the monitor first alerted 9.0 hours after the outage began, because no invoice was waiting before 8.5 hours in, and a monitor that depends on traffic cannot fire without one. Moving the same outage window across the data, in 19 of 20 positions nothing could fire. The daily reconciliation could not read finance until the outage ended and flagged it 36.2 hours after it began. This rests on one event and one seed.
- Of 126 closed deals, 35 had an accepted quote in the data and 13 passed the readiness gate at close. The other 91 have no quote in the synthetic data and stay in the fix queue, where each failure has a named owner role.
- Duplicate protection depends on finance honoring the keys, which is open decision 6. With keys honored, a repeated request returns the original invoice. With keys ignored, the sender's own lookup still prevents its own repeats, but duplicate delivery by finance made 213 extra invoices in the chaos runs, and reconciliation reported all 213.
- The first chaos test passed even with the sender's safety check removed, because the finance stand-in did the work. A reviewer found this, and the suite now also runs against a stand-in that ignores the keys.
- The daily reconciliation finds the injected finance errors, but it cannot see a wrong invoice formula, because it takes its expectation from the builder. Separate hand-checked tests cover the formula.
- The step the build recommends cutting is calendar proration of the first period (billing a part month or quarter at the start). It is the source of one-day invoices. The default setting still keeps it on, so the build recommends a cut it does not make. Whether it stays is open decision 2.

![Age of the oldest waiting invoice in the simulated outage: the monitor alerts about 9 hours after it starts and the daily reconciliation about 36 hours after](reports/charts/detection_outage.png)

Full statistics, with every caveat: [`FINDINGS.md`](FINDINGS.md). Report files: [`reports/`](reports/).

## How the parts work

| Part | What it does | Where |
| --- | --- | --- |
| Readiness gate | Eleven checks at close, plus a quote check first and numeric bounds on payment terms and term. A blank is never filled. Each failure is a fix-queue row with a reason and an owner role. | `d2ilib/gate.py` |
| Invoice builder | Quote lines to an invoice schedule: annual, quarterly or monthly, calendar stub first period where config says so, one-time lines on invoice 1, quote-level discount and credit lines carried through. Decimal money. | `d2ilib/builder.py` |
| Sender | One idempotency key per invoice (a label that lets finance recognise a repeat of the same invoice). When finance honors keys, a repeated request returns the original invoice. When it does not, the sender's own protection is the rule of looking up by key before any resend, but duplicate delivery by finance itself is not prevented. Bounded retries with backoff on a simulated clock, dead-letter queue (invoices that could not be sent wait there for a person), daily redrive. After a timeout the next step is a lookup by key, never a blind resend. The queue is kept in SQLite: an item is marked as attempting before the create call, and an item found attempting after a restart is treated as ambiguous, so its first step is a lookup. A new item also starts with a lookup. | `d2ilib/sender.py` |
| Finance stand-in | Create, get and list invoices in a JSON file. Faults: timeout, lost response, duplicate delivery, rejection with a reason, outage window, slow period. | `d2ilib/finance_stub.py` |
| Reconciliation | Daily. Missing (tagged with the queue it sits in; a void or cancelled invoice counts as missing), duplicate, amount mismatch (net, VAT, gross, VAT rate, exact), currency mismatch, wrong customer, field mismatch (entity, VAT ID, period dates, payment terms, due date), invoice without a deal. | `d2ilib/reconcile.py` |
| Monitor | Queue age, error rate, reconciliation gap. Thresholds in config. | `d2ilib/monitor.py` |
| Runbook | What to check first for each signal, with the thresholds filled in. | `reports/RUNBOOK.md` |

Every rule and threshold is in `config.yaml`. The inputs the shared data lacks come from `d2ilib/generate_inputs.py` (own seed). It writes `inputs/` for the pipeline and `answer/` for validation only. A test proves the pipeline never opens `answer/`: a source scan, a record of every file opened during a run, and an identical output when the folder is absent.

## Reports

All are rebuilt by one command and are identical on every run (PNG bytes may differ between matplotlib versions).

- `reports/READINESS.md` and `reports/fix_queue.csv`: ready at close and the fix queue.
- `reports/LAG.md`: what the lag figures can and cannot show, the effect of faults on ready deals, and the assumed baseline. No chart.
- `reports/DETECTION.md`: thresholds, detection times for two scenarios, alert-hours, with a chart.
- `reports/CHAOS.md`: every fault profile, 6 seeds each, against both kinds of finance stand-in.
- `reports/RUNBOOK.md`, `reports/SUMMARY.md`.
- `VALIDATION.md`: the gate and the reconciliation against the injected problems.
- `FINDINGS.md`: the full statistics behind the summary at the top.

## What breaks, and how it was found

- The first version of the chaos suite passed 42 of 42 runs, and a separate reviewer that had not seen the build being made showed that this said little about the sender. With the sender's lookup removed, all 42 still passed, because the stand-in honored keys. With retries made unlimited so that nothing ever reached the dead-letter queue, all 42 still passed, because no invariant looked at it.

  The suite was changed: it now runs the whole matrix a second time against a stand-in that ignores keys, it counts the sender's own creations per key, it checks that no item goes past its attempt limit, and it asserts that the outage drives items into the dead-letter queue. Both mutations are permanent tests and each makes the suite fail (the lookup mutation only when finance ignores keys).
- Crash safety. The reviewer killed the sender after the create call and before its local write. With finance ignoring keys, the restart sent again and finance held 2 invoices for one key. With finance honoring keys, the restart got a replay and recorded it as created. A whole-run replay against a finance file that survived gave 182 invoices from 91, because the pipeline deleted the finance file at the start of every run and so never met surviving state.

  The sender kept its queue only in memory. Now the queue is written to SQLite, an item is marked attempting before the call, and an item found attempting after a restart starts with a lookup. A kill at each of the three points gives one invoice per key under both kinds of finance, and the killed item is recorded as found by key, not created.

  A replay with the queue lost but finance kept gives 91 invoices from 91 under both kinds of finance, and 182 from 91 when finance ignores keys and the first lookup is switched off (a test pins that). What is not made safe: the gate, the fix queue and reconciliation are rebuilt from the CRM side on every start in this simulation and are not killed in the tests; a power loss during a SQLite commit relies on SQLite and is not tested; the monitor's call history is not persisted.
- Values that crash the builder. The reviewer put payment terms of "abc", "-5" and "9999" through the gate: all three passed, and "abc" raised ValueError in the builder and took down the whole batch, because nothing isolated one deal. A term of 0 raised a decimal division error. Lowercase or spaced VAT IDs failed as bad format, which would be a false alarm on real data.

  Now payment terms and term must be whole numbers within bounds in `config.yaml` (1 to 365 days, 1 to 60 months), VAT IDs are stripped of whitespace and upper-cased before the format check and on the invoice, and each deal is gated and built on its own: a failure in the gate or the builder becomes a fix-queue row for that deal (`gate_error`, `build_failed`) and the rest continue. The bounds are assumptions.
- Key and payload. The reviewer showed that the key (deal, quote and period) means a re-quote on an already invoiced deal gets a new key and a second invoice for the same period, that the stand-in compared only five fields so a changed entity, lines or period start with the same totals was silently replayed, and that the expected invoice was frozen when the deal became ready, so a CRM edit after that was never noticed.

  Now the stand-in compares a hash of the whole payload (a reused key with any difference is rejected, not replayed), the pipeline stops a second quote for a deal and period that already has an item and sends it to the fix queue as `requote_after_invoice` (a change that needs a person), and the deal is gated and built again at send time, just before each create call: a change since ready stops the send with `changed_after_ready` and nothing is created from the frozen invoice.

  A test removes the send-time check and shows the frozen invoice going out under the old name. The credit note path that a real change would need is not built. Changes after an invoice is created, and in future periods already created in finance, are not watched.
- The ad hoc sweep of 60 seeds mentioned in the change log was not kept in the repo and is not evidence here. The invariants hold for the faults, rates and seeds in `config.yaml`. They do not say that no other fault breaks them.
- The check that each fault really fired failed for the slow period on one seed: no timeout landed in the slow window. The check now counts calls made inside the window, and a profile whose fault never fired fails. The slow window was also widened: at the default seed, the two deals that closed in the first window were still in the fix queue, so no invoice was sent while it was active.
- Reconciliation reads finance through the same API. During an outage its read fails, so it found the gap only after finance came back: 27.8 hours after the first affected invoice was ready and 36.2 hours after the outage began, against 0.5 and 9.0 hours for the monitor. The monitor signals exist for that reason. The gap between 0.5 and 9.0 hours is the blind spot of a monitor that depends on traffic: the first invoice became ready 8.5 hours into the outage, and before that no call was made and no invoice waited, so nothing could fire. That is stated as a failure mode in `DESIGN.md`. A reconciliation that reads a separate export would not have the read limit (not built).
- The first draft of queue age ignored invoices waiting in the dead-letter queue for the daily redrive, which would have made the signal go quiet after the retries ran out. It now counts them. Items rejected by finance are not counted, because a person owns them. Found while writing the monitor, before any run.
- With the sender worker stopped, the error rate has no calls to measure. It stayed quiet in the simulation. Queue age and the reconciliation gap fired.
- The lag report was wrong twice. A first draft said the lag of deals ready at close was bounded by the 15-minute tick, and the text was corrected after a longest lag of 2565 minutes showed up. The reviewer then showed that the real reason is different: close times are generated on the tick grid, so the lag for ready deals is exactly zero by alignment, and the 2565-minute case is a fault.

  The fix-queue figures are the configured fix delays, and the baseline is generated independently of readiness, so 6 against 8 days between two groups was chance. The ready-deal cell was removed from the comparison, the chart was dropped, the explanation was rewritten, and a test moves one close time off the grid to show the wait appear.
- Mutation checks on the tests: changing the proration divisor in the builder fails 53 of 158 builder tests, and removing the sender lookup fails 3 sender tests and, against a finance stand-in that ignores keys, every chaos run with a lost response.
- The reconciliation and gate counts have zero misses and zero false alarms. Two pieces of code written together would give that. The gate cannot see a well-formed but wrong VAT ID or email, and the injected cases of that kind pass it.

## What was cut

- Credit notes and mid-term changes. Designed in `DESIGN.md` section 10, not built: the shared data has no amendment records. A re-quote on an invoiced period, or a change after ready, stops and goes to the fix queue for a person.
- Real tax. VAT rates are placeholders. No registry lookup of VAT IDs, no place-of-supply rules, no e-invoicing format, no legal numbering.
- Creating each invoice at the start of its period. The builder creates every invoice of a deal in finance at close: 89 invoices at the end of the default run, 56 of them dated in the future, and up to 13 for one deal (a 36-month term billed monthly would give 36). Real systems usually create an invoice at the start of its period or keep a schedule object. The consequences here: invoice numbers are taken at close, not in period order; voiding a future invoice if the contract changes needs a finance action per invoice; a change to the deal after close has to be pushed into invoices that already exist (it stops and goes to a person today).
- A minimum billed period. A stub period can be one day long and then gets its own invoice: the report's worked example is EUR 3839.28 for one day. The shortest period in this data is 3 days (EUR 4469.04, deal D00367). Merging a short stub into the next period is an open decision.
- A fix path for a deal with no accepted quote. The 91 such deals fail the gate and stay in the fix queue for good in the simulation.
- A comparison of the deal amount with the quote total. It is not meaningful (see above). The check compares annual recurring values and only warns.
- The error rate of the manual process (wrong invoices). Only its lag is assumed.
- Payment, collection and dunning.
- A business calendar. Fix delays are calendar hours and the pipeline runs around the clock.
- Circuit breaker, jittered backoff, rate limits, a reconciliation that reads finance by a path other than the API.
- Writing the invoice number back to the CRM and routing alerts to people.
- A fix that introduces a new gap. In the simulation every fix works.

The one step to cut first, if scope has to shrink: calendar proration of the first period (`DESIGN.md` section 11). Setting its three flags to false is a tested path. The default config leaves proration on for monthly and quarterly billing, so the build recommends a cut that it does not make. Proration is also the source of the one-day first invoice in open decision 13. Whether it stays in is the owner's decision (open decision 2).

## What a real hand-off has that this does not

- Amendments and re-quotes after close. Here a re-quote on an invoiced period stops and waits for a person, and there is no watch on a deal after its invoices exist beyond the send-time check. Real hand-offs get upsells, downgrades, early terminations and renewals, each needing credit notes or new schedules.
- Billing schedules and invoice numbering owned by the finance system. Here the pipeline builds every invoice and finance only stores it, with a number taken from a counter.
- Key expiry in real finance APIs. The stand-in keeps every key for ever. Real systems expire keys, and a key that expires inside the retry window turns a replay into a new invoice (open decision 11).
- Master data for the purchase order and the legal entity. Here both come from a generated billing record. Real billing details sit in a finance master that can disagree with the CRM, and a customer can be missing there (the stand-in has one rejection reason for it).
- Real tax: place-of-supply rules, rates in force on the invoice date, VAT ID validation against a registry, e-invoicing formats and legal numbering. The VAT here is a placeholder table.

## How it is tested

- `python -m pytest workflows/deal-to-invoice -q`.
- Gate: hand-made records for each reason, boundaries at the tolerance, blanks never guessed.
- Builder: hand-computed schedules (quarterly with a 17 of 90 day stub, monthly remainder, two-year terms, quote-level discount, credit line) and 144 generated cases against a second, separately written calculation in `tests/oracle.py` (the oracle: exact fractions, day-by-day counting, no shared code), plus all 35 shared deals.
- Crash safety (`tests/test_crash.py`): the sender is killed before the create call, after it and before the local write, and after the write, then restarted from the queue on disk, against a finance stand-in that honors keys and one that ignores them; the same day is replayed twice against finance state that survived, with the queue kept and with the queue lost.
- Sender: backoff schedule, the lost-response rule, redrive limits, rejections, and the no-duplicate property against a stand-in that ignores keys.
- Finance stand-in, reconciliation and monitor: each fault, each finding kind, each threshold on and below the line.
- Chaos: 84 runs (the matrix against a stand-in that honors keys and against one that ignores them), plus tests that the suite fails when the lookup is removed (keys ignored) and when nothing is dead-lettered.
- The generator: same seed, same bytes; the committed inputs equal a fresh generation; the pipeline never opens `answer/`.
- Reports: regenerate byte for byte; no em dashes; every chart referenced; the numbers quoted in this README match the code.

## Decisions a team would need to make

1. Seller country and the VAT table. `company/` does not say where Nethbrook is based. Config assumes Germany.
2. Whether first-period proration stays in. It is the step recommended to cut, but the default config leaves it on, and it is the source of the one-day stub invoice in decision 13. This is the owner's decision.
3. Which gate checks block invoicing and which only warn. All block here. Also whether a customer billing record may fill a blank payment term on the quote (it does not here).
4. Retry limit, backoff, and the daily dead-letter redrive (6 attempts, 5 redrives). The waits between the 6 attempts are 15, 30, 60, 120, 240 minutes. `config.yaml` also sets a cap of 480 minutes (8 hours), which is never reached with 6 attempts, so the cap does nothing at this setting.
5. Monitor thresholds (queue age 120 minutes, error rate 50 percent over 60 minutes with at least 4 calls, any missing invoice after 12 hours) and who receives the alerts.
6. Whether finance can honor idempotency keys. The duplicate defense depends on it.
7. Who owns each fix-queue role, and target fix times. The simulated fix delays are assumptions.
8. The manual baseline (median 6 days, sigma 0.6, 15 percent long tail). It is a placeholder to be replaced by a measured lag.
9. Whether the deal-amount check blocks or only warns, and its tolerance (1 percent here, mode `warn`). The shared data ties the quote's annual recurring value to the deal amount closely but not exactly (largest gap 1.33 percent), and a real CRM may not tie them at all.
10. What happens to a closed-won deal with no accepted quote. Here it fails the gate and waits for sales ops. No correction path is built.

11. Whether the real finance API can look up an invoice by idempotency key, and for how long it keeps keys. The sender relies on both: after any ambiguous result and before the first send it lists invoices filtered by key, and the stand-in supports that filter. If the real API cannot filter by key, the lookup rule needs another route, such as a search on the deal and period, and the duplicate defense changes. If keys expire, a key must stay valid for the whole retry window: with the settings in `config.yaml` that is up to 5.6 days from the first attempt to the last possible redrive (an upper bound computed from the retry limit, the backoff and the redrive limit). A key that expires inside that window turns a replay into a new invoice. The stand-in never expires keys.
12. What a re-quote or an edit after ready should do. Here it stops and waits for a person. The credit note path that would amend an invoice is not built.

13. Whether a stub period below some length should be merged into the next period, and the length. There is no rule today: a first period can be one day long (the worked example in `reports/READINESS.md`), and that stub exists because proration is on (decision 2).

## Run it

```
pip install -r workflows/deal-to-invoice/requirements.txt
python workflows/deal-to-invoice/run.py            # inputs, answer files, reports, charts, VALIDATION.md
python -m pytest workflows/deal-to-invoice -q
```

Measured on shared machines: `run.py` took 75 seconds to 2 minutes 16 seconds, and the tests took 2 minutes 55 seconds to 4.5 minutes. The CI job has a 20 minute limit.

Python 3.12 or later; standard library (SQLite included), PyYAML, matplotlib and pytest only. No pandas. No network calls. The shared data is read, never changed. The repo's CI file has a job for this folder: it installs the requirements, runs the tests and `run.py` on Python 3.12, and fails if a generated text report changes (PNG files are not compared).
