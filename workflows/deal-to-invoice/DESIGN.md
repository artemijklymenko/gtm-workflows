# Design: from closed-won to issued invoice, built to survive the integration breaking

Written before any code. Later changes are dated amendments at the end. Company: Nethbrook (fictional, EUR). CRM side: `data/out/*.csv`. Everything else (billing details, the manual baseline, the finance system, the faults) is generated or simulated by this build. No real CRM, no real finance system, no network.

## 1. The problem in three lines

1. A deal closes in the CRM. Some days later someone in Finance types an invoice by hand.
2. Invoices go out late. Some are wrong, because the quote, the billing contact or the VAT ID was incomplete at close and nobody looked.
3. When the link between the two systems stops, nobody notices until a customer asks or the month-end close finds the gap.

Business questions:

1. How long from closed-won to issued invoice?
2. Which deals are not ready to invoice at close, and why?
3. When the hand-off breaks, what breaks first, and how is it found? The design aims for the same day.

## 2. What this is and is not

- All data is synthetic. The billing gaps, the injected CRM edits, the baseline lag and the finance faults were created by the same build that handles them. No result here is blind or independent. The checks test that the code finds what the generator put in.
- The finance system is a stand-in: a small file-backed stub with a fault injector. It is not a model of any real product.
- Tax handling is simplified (section 9). It is not tax advice and not a compliant invoicing system.
- The lag comparison shows a mechanism. Both sides are simulated and the baseline lag is an assumption typed into config. It says nothing about real time saved.

## 3. The workflow on one page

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

Every deal is in exactly one named place at any time: not yet closed, fix queue, send queue, dead-letter queue, or invoiced. That sentence is the main invariant and is tested.

## 4. Scope

- In scope (as first written): closed-won deals in `deals.csv` that have an accepted quote in `quotes.csv`. At the time of writing that is 35 deals, each with its own account and customer row. See the amendment of 2026-12-01 on scope: every closed-won deal in the window now enters the pipeline.
- 35 deals is small. Per-group numbers rest on a few deals each. Charts and tables mark small samples (under 20 deals), and the simulation is repeated over many seeds so that the pipeline side has more than one draw.
- The quote is the source for lines, quantities, prices, discounts, term, billing frequency and payment terms. The customer table and the generated billing details are the source for entity, contact, VAT ID, PO and currency.
- A deal amount in `deals.csv` can differ from its quote (credit lines, quote-level discount). The invoice follows the quote. As first written, the difference was not a gate check (see the amendment on scope).

## 5. The stages

### 5.1 Readiness gate at close

Runs when a deal is first seen as closed won, and again each time an owner fixes something. Nothing is guessed: a missing value is never filled from a default or from another field. Each failed check makes one fix-queue row with a reason code and an owner role.

| Reason code | Check | Owner role |
|---|---|---|
| `no_legal_entity` | Billing legal entity present | Finance ops |
| `no_billing_contact` | Billing contact name and a well-formed email present | Account manager |
| `no_vat_id` | VAT ID present where the config says it is needed (customer in another EU country than the seller) | Finance ops |
| `bad_vat_id_format` | VAT ID present but not well formed for its country (format only, no registry lookup) | Finance ops |
| `no_po_number` | PO number present where the customer requires one | Account manager |
| `lines_do_not_add_up` | Each line value equals unit price times quantity times the unit factor, and the lines with the quote-level discount equal the quote totals within a tolerance in config | Sales ops |
| `currency_unsupported_or_mismatch` | Quote currency is in the allowed list and equals the billing currency | Finance ops |
| `no_payment_terms` | Quote payment terms present | Sales ops |
| `no_term` | Term in months present on every recurring line | Sales ops |
| `no_billing_frequency` | Billing frequency present on every recurring line | Sales ops |
| `billing_frequency_conflict` | The lines disagree with each other, or with the customer billing record | Finance ops |

The gate reads only data the system would have at close. It reads no answer file.

Fix-queue handling in the simulation: each row gets a fix delay drawn from a range per owner role (config). When the delay ends, the corrected value is read from a corrections file (what the owner would enter), and the deal goes through the gate again. This assumes every fix works. That is a simplification, stated again in the README.

### 5.2 Invoice builder

- Input: the deal, its accepted quote, its lines, the billing record. Output: a schedule of invoices, each with lines, tax and a key.
- Money is `decimal.Decimal`, quantized to cents with half-up rounding. No floats in money.
- Recurring line total for the term: `line_value_eur` (an annual value) times term months over 12, then the quote-level discount, rounded once per line. One-time lines: the one-time charge with the quote-level discount. Line discounts are already in the unit price. Negative lines (service credit) carry through as negative amounts.
- Period length comes from the billing frequency: monthly 1, quarterly 3, annually 12 months. If the term is shorter than one period, there is one period for the whole term.
- Without proration, periods start on the service start date and each full period is the line total divided by the period count, rounded, with the last period taking the remainder so the sum is exact.
- With proration for a frequency (config, per frequency), periods follow calendar months, quarters or years. The first period is a stub from the service start to the end of the calendar period, charged as the regular period amount times days over days in the calendar period. The last period is the complement and takes the remainder. The sum is still exact.
- One-time lines are billed once, on the first invoice.
- Service start is the close date plus a number of days from config (an assumption).
- Invoice date: the first invoice is dated the day it is created. Later invoices are dated the first day of their period and are created in advance with status `scheduled`.
- Invoice key: `<deal_id>:<quote_id>:<period_no>`. It is the idempotency key. Reconciliation does not join on it: it joins on deal and period, so a copy made by hand under another key is still found.
- Test oracle: a second calculation, written separately in the tests with `fractions.Fraction` and a day-by-day count, checks every invoice total and the sum per deal, the way `quote-approval-routing` uses an oracle. The oracle shares no code with the builder.

### 5.3 Sender that is safe to retry

- One send-queue item per invoice, holding the payload and the key.
- Each attempt calls create invoice with the key. Outcomes:
  - Created: item done, finance id stored.
  - Rejected with a reason: not retried, because the same payload fails again. Goes straight to the dead-letter queue with the reason.
  - Service unavailable: definite failure, nothing created. Retry after backoff.
  - Timeout or connection lost: ambiguous. The invoice may or may not exist.
- The lost-response rule (also applied to a new item and to an item found mid-send after a restart): after any ambiguous outcome, the next action is a lookup by key in finance, never a blind resend. If the lookup finds the invoice, the item is done. If it finds nothing, the next attempt is a normal send. If the lookup itself fails, the lookup is retried. This rule holds in the dead-letter redrive too: a redrive starts with a lookup.
- Backoff: base, factor and cap in config, on a simulated clock. No real sleeping. A bounded number of attempts, then dead letter.
- The finance stub honors idempotency keys by default (config). A request with a known key returns the original invoice. With that switched off, a duplicated delivery creates a second invoice. The chaos tests show both cases, and the second case is what reconciliation is for.
- Dead-letter queue: items with a reason (`rejected:<reason>` or `retries_exhausted`). A daily redrive (config hour, limited number of redrives per item) gives retries-exhausted items a fresh budget. Rejected items are not redriven. They wait for a person.

### 5.4 Daily reconciliation

- Runs once a day at a config hour. Compares the expected invoices (from the CRM side and the builder, for every deal that passed the gate) with the finance list.
- Findings:
  - `missing`: expected invoice not in finance, and the deal passed the gate more than a grace period ago. Each missing finding says whether the item sits in a named queue. A missing invoice that sits in no queue is a silent failure.
  - `duplicate`: more than one active finance invoice for one deal and period. The key is not used, so a copy under another key counts. A void or cancelled invoice is not active and counts as missing.
  - `amount_mismatch`: net, VAT, gross or VAT rate differs from the expected value. No tolerance.
  - `currency_mismatch`, `wrong_customer`.
  - `field_mismatch`: legal entity, VAT ID, period dates, payment terms, the invoice date of a later period, or the due date differs.
  - `invoice_without_deal`: a finance invoice whose deal is not a closed-won deal in scope, or whose period is not on the schedule.
- The expected values come from the builder, so a wrong builder passes. Only the oracle tests catch that.
- This is the control that finds a silent failure, because it reads finance and the CRM and ignores what the sender believes.

### 5.5 Monitor and runbook

Three signals, evaluated every hour of simulated time, thresholds in config:

| Signal | Meaning | Threshold in config | Blind when |
|---|---|---|---|
| Queue age | Age of the oldest invoice that passed the gate and is not yet in finance | 120 minutes | Never, if the gate and queue run. Late on a slow trickle of deals |
| Error rate | Share of failed send calls in the last 60 minutes, with a minimum number of calls | 50 percent, at least 4 calls | Nothing is attempted (worker stopped) or no deal closed |
| Reconciliation gap | Count of expected invoices missing after the grace period, at the last daily run | 1 | Up to a day late by construction |

The runbook (`reports/RUNBOOK.md`, generated with the config values) says what to check first for each signal.

## 6. Failure modes

| What breaks | How it shows | How it is found | What the system does |
|---|---|---|---|
| Billing detail missing or malformed at close | Gate failure row | Gate, at close, same day | Fix queue with reason and owner role. No invoice is built. |
| Quote lines edited after acceptance so they no longer add up | `lines_do_not_add_up` | Gate | Fix queue to Sales ops |
| Finance call times out | Failed attempt | Error rate, queue age | Retry with backoff, lookup by key first |
| Finance creates the invoice but the reply is lost | Caller sees a timeout, finance has the invoice | Lookup by key on the next step. Reconciliation if the lookup were skipped | Never resend blind. Item completes from the lookup |
| Same request delivered twice | Two create calls with one key | Stub returns the original when it honors keys. Otherwise reconciliation `duplicate` | No second invoice when keys are honored |
| Payload rejected | Reject with a reason | Immediately | Dead-letter queue, owner Finance ops, not redriven |
| Outage | Every call fails | Error rate and queue age within hours, reconciliation at the next daily run | Retry, then dead-letter after the limit, then daily redrive |
| Slow period | Timeouts rise, creation slower | Queue age, error rate | Same as timeout |
| Outage or stop while there is no traffic | No invoice is ready, so no call is made and nothing waits | Nothing fires until the first invoice is affected. Queue age and error rate are blind. The daily reconciliation also cannot read during an outage | Not detectable by these signals. Detection time counts from the first affected invoice, not from the start of the outage. A heartbeat call is not built |
| Sender worker stopped | No attempts at all | Queue age and reconciliation gap. Error rate stays quiet | Items wait in the queue. Alert on age |
| Invoice amount or customer changed in finance by hand | Finance differs from the CRM | Reconciliation | Finding, no automatic correction |
| Invoice deleted in finance | Missing with no queue | Reconciliation, marked as a silent failure | Finding |
| Invoice created by hand with no deal | Orphan in finance | Reconciliation | Finding |
| Finance does not honor idempotency keys | Duplicates after duplicate delivery | Reconciliation | Finding. This is the case the key cannot cover |

## 7. Time, inputs and the answer file

- Clock: simulated, in minutes, in a fixed tick (15 minutes in config). The sender, the fix queue, the monitor and the reconciliation are driven by the same clock. Nothing sleeps.
- Close time of day: the shared data has dates only. The generator adds a close time per deal.
- The generator (own seed, own tests) writes:
  - `inputs/billing_details.csv`: per customer, legal entity, billing contact name and email, VAT ID, PO required and PO number, billing frequency, payment terms, billing currency, with gaps.
  - `inputs/corrections.csv`: what an owner would enter when a fix row is worked.
  - `inputs/crm_edits.csv`: edits applied to quote lines after acceptance (the "CRM state"). The corrections undo them.
  - `inputs/crm_close_times.csv` and `inputs/manual_baseline.csv` (date the old process issued the invoice by hand).
  - `answer/injected_problems.csv`: every gap and edit, by deal. The pipeline code never reads it. A test proves that two ways: pipeline output does not change when the file is deleted or altered, and no file open during a run touches it. Only the validation code (`d2ilib/validation.py`, called by `run.py`) reads it.
- Some injected gaps cannot be seen by the gate on purpose (a wrong VAT ID with a valid format, a wrong contact with a valid email). They are listed apart in `notes/VALIDATION.md` and are not counted as misses.
- Baseline lag: drawn from a distribution in config (a log-normal body plus a share of long-tail deals). It is an assumption.
- Finance-side errors for the reconciliation validation (14 single kinds, such as a deleted or voided invoice, a changed amount, VAT, currency or customer, a duplicate, an orphan, and two overlapping patterns) are injected after a run into the stub store by a separate injector, which writes its own answer file.

## 8. Evidence

- Chaos tests: the whole pipeline under each fault alone and under all together, with several seeds, at stress rates from config. Invariants:
  1. Every deal is in exactly one named place (fix queue, send queue, dead-letter queue or invoiced). A deal that is invoiced has each key in finance. A deal in the fix queue has an open row and no invoice. A deal that is not ready has no invoice.
  2. Finance honors keys: no key appears twice. Finance ignores keys: the sender created no key twice, every extra invoice came from a duplicate delivery, and reconciliation reports exactly those.
  3. For deals with all invoices in finance, the sum of finance net and gross equals the schedule built from the quote (checked against the oracle). This compares finance with the builder's own output and the oracle, not with the CRM deal amount.
  4. No item goes past its attempt limit without being dead-lettered.
  5. Reconciliation finds only duplicates and missing invoices that sit in a named queue.
- If an invariant fails, that is a finding. The cause is fixed and the CHANGELOG records it.
- Lag: closed-won to invoice issued in the simulated pipeline, by group. It does not support a comparison with the assumed baseline (see the amendment on the lag report).
- Detection time for the injected outage: time to the first monitor alert and to the first reconciliation finding, from the start of the outage and from the first affected invoice, with the thresholds used.
- `notes/VALIDATION.md`: gate against injected gaps (caught, missed, false alarms) and reconciliation against injected finance errors. All counts come from code.

## 9. Tax, simplified

- One VAT rate per customer country, from a table in config. The rates are placeholders for the build and not current law.
- Customer in the seller country: charged at that country's rate.
- Customer in another EU country with a VAT ID: rate 0, note "reverse charge". Without a valid-looking VAT ID the gate stops the deal.
- Customer outside the EU: rate 0, note "outside scope, simplified".
- No place-of-supply rules beyond this, no rounding rules per jurisdiction, no e-invoicing format, no credit note numbering law. Not tax advice and not a compliant invoicing system.
- The seller country is not stated in `company/`. Config assumes one and the choice is an open decision.

## 10. Credit notes and mid-term changes (design only, not built)

- Credit note: a new document type that refers to the original invoice number, carries negative lines and its own idempotency key (`cn:<invoice key>:<seq>`). It needs a reason code and an approver. Reconciliation would expect the original invoice plus its credit notes to equal the amended total.
- Mid-term change (seat increase, add-on, downgrade): the CRM must emit an amendment record with an effective date. The builder would compute a delta schedule: a pro-rata line on the next open invoice, or a new invoice, by a config rule. Future scheduled invoices that are still unissued would be replaced by new versions with a version suffix in the key. Issued ones are never edited, only credited.
- Reconciliation would then compare finance with the sum of the original schedule and all amendments.
- Not built: no amendment data exists in the shared CRM tables.

## 11. The one step to cut

Calendar-aligned proration of the first period. It is the largest source of extra invoices (a stub at both ends) and of rounding rules, for amounts a customer sees once. Anniversary billing (periods that start on the service start date) needs none of it. Proration is built because the brief asks for it where config says so, with a tested all-off path. The default config turns it on for monthly and quarterly billing only, so that the path is exercised. Setting all three flags to false is the cut. The step recommended to cut is therefore on by default, and it is the source of the one-day stub invoice in open decision 13 (README). Whether it stays in is the owner's decision (section 12, item 2).

## 12. Open decisions (owner to confirm)

1. Seller country and the VAT table.
2. Whether proration stays in at all (section 11). It is the step recommended to cut, the default config leaves it on, and it is the source of the one-day stub invoice in README open decision 13. The owner decides.
3. Which gate checks block invoicing and which only warn. All block in this build.
4. Retry limit, backoff and the daily dead-letter redrive. With 6 attempts the waits are 15, 30, 60, 120 and 240 minutes. The 8-hour cap in `config.yaml` is never reached at this setting.
5. Monitor thresholds and the reconciliation grace period.
6. Whether finance can honor idempotency keys. The whole duplicate defense depends on it, with reconciliation as the fallback.
7. Who owns each fix-queue role and the target fix times.
8. The manual baseline (median 6 days, sigma 0.6, 15 percent long tail). It is a placeholder to be replaced by a measured lag.
9. Whether the deal-amount check blocks or only warns, and its tolerance (1 percent here, mode `warn`). The shared data ties the quote's annual recurring value to the deal amount closely but not exactly (largest gap 1.33 percent), and a real CRM may not tie them at all.
10. What happens to a closed-won deal with no accepted quote. Here it fails the gate and waits for sales ops. No correction path is built.
11. Whether the real finance API can look up an invoice by idempotency key, and for how long it keeps keys. The sender relies on both: after any ambiguous result and before the first send it lists invoices filtered by key, and the stand-in supports that filter. If the real API cannot filter by key, the lookup rule needs another route, such as a search on the deal and period, and the duplicate defense changes. If keys expire, a key must stay valid for the whole retry window: with the settings in `config.yaml` that is up to 5.6 days from the first attempt to the last possible redrive (an upper bound computed from the retry limit, the backoff and the redrive limit). A key that expires inside that window turns a replay into a new invoice. The stand-in never expires keys.
12. What a re-quote or an edit after ready should do. Here it stops and waits for a person. The credit note path that would amend an invoice is not built.
13. Whether a stub period below some length should be merged into the next period, and the length. There is no rule today: a first period can be one day long (the worked example in `reports/READINESS.md`), and that stub exists because proration is on (decision 2).

The README lists the same 13 decisions. Items 1 to 7 are shorter here. Where they differ, the README has the longer wording.

## Amendments

### 2026-12-01: monitor definitions (while writing the monitor, before any run)

- Queue age counts invoices that passed the gate and are not in finance, including items in the dead-letter queue that wait for the daily redrive. Without them the signal would go quiet after the retries ran out. Items rejected by finance are not counted, because a person owns them.
- The reconciliation gap signal leaves out missing invoices that sit in the rejected dead-letter queue, for the same reason. Reconciliation still lists them, tagged with the queue.

### 2026-12-01: reconciliation reads finance through the API (found in the first full run)

- Reconciliation lists finance invoices through the same stand-in API. If the read fails (timeout, outage), it retries at every tick until a read works. During an outage it therefore reports only after finance is back. The monitor signals aim at same-day detection. In the one outage tested, the first alert came 9.0 hours after the outage began (see `notes/FINDINGS.md`). A separate export path for reconciliation is not built.

### 2026-12-01: inputs and scenarios added while building

- Corrections: a `corrections.csv` holds what an owner would enter when a fix row is worked. For the two natural blank payment terms in the shared data the correction is 30 days, the company standard (an assumption).
- The slow period in config is now 2026-08-17 to 2026-08-31. The first window (3 days) held no sent invoice at the default seed, because both deals that closed in it were in the fix queue.
- A worker-stopped scenario was added to the detection report, because the error rate cannot see it.
- Finance-side error kinds for the reconciliation validation: deleted, duplicate (a hand-made copy with another key), amount, customer, orphan.
- The chaos tests count calls made inside each fault window, so a fault that never fired fails the test.

### 2026-12-01: chaos suite against both kinds of finance (after the review by a separate reviewer)

- The chaos matrix runs against a finance stand-in that honors idempotency keys and against one that ignores them. Only the second run exercises the sender's own duplicate defense, because with keys honored the stand-in hides a missing lookup. The invariants differ by mode (section 8 lists them as they were first written; `d2ilib/simulate.py` `check_invariants` is the current list). Two permanent mutation tests (no lookup, no dead-lettering) must make the suite fail.

### 2026-12-01: crash safety of the sender (after the review by a separate reviewer)

- The send queue is persisted in SQLite. An item is marked attempting before each create call; on start, an item found attempting is ambiguous and its first step is a lookup by key. New items also start with a lookup. The finance stand-in file is written atomically. A simulation run no longer deletes finance state: a fresh folder per run, or an explicit state folder to resume. The tests kill the sender before the call, after the call and before the local write, and after the write. Section 5.3 above describes the sender as first written; this amendment replaces its "in memory" assumption.

### 2026-12-01: scope and the deal amount (after the review by a separate reviewer)

- Every closed-won deal that closed in the window enters the pipeline (126 of the 161 in the shared data). A deal with no accepted quote fails the gate with `no_accepted_quote`, owner role sales ops. The simulation has no correction for it, so its fix row stays open. The earlier text of this section ("35 deals", "the other deals are left out") described a scope that hid 91 deals.
- The deal amount is an annual recurring value, and the shared data ties the quote's annual recurring value to it, not the quote total (`data/README.md`). The gate gains a check of the quote's annual recurring value, rebuilt from the lines, against the deal amount, with a tolerance in `config.yaml`. It warns by default. Block or warn is an open decision. Invariant 3 is reworded: it checks that finance equals the schedule built from the quote. It does not compare finance with the CRM deal amount.

### 2026-12-01: reconciliation compares more fields (after the review by a separate reviewer)

- Reconciliation joins on deal and period (not on the key; the duplicate finding is per deal and period, so a hand-made copy with another key is found) and compares net, VAT, gross, VAT rate, currency, customer, legal entity, VAT ID, period dates, payment terms, the invoice date of later periods and the due date. Amounts have no tolerance. A void or cancelled invoice counts as missing. The expectation still comes from the builder, so a wrong builder passes it. Section 5.4 above lists the findings as first written.

### 2026-12-01: gate hardening (after the review by a separate reviewer)

- Added reasons: `no_accepted_quote` (first, and alone when it applies), `invalid_payment_terms`, `invalid_term` (whole number within bounds in config), `gate_error` and `build_failed` (an exception in the gate or the builder for one deal). The VAT ID is normalised (whitespace removed, upper-cased) before the format check and on the invoice. Each deal is gated and built on its own, so one deal's failure is a fix-queue row and not a stopped batch. The table in section 5.1 lists the eleven original checks.

### 2026-12-01: key and payload (after the review by a separate reviewer)

- The key is still `deal:quote:period`. The stand-in compares a hash of the whole payload when a key repeats. A second quote for a deal and period that already has an item is stopped before it is queued and goes to the fix queue (`requote_after_invoice`). The deal is gated and built again just before each create call and a change since ready stops the send (`changed_after_ready`). The design depends on two API capabilities of the real finance system: a lookup of an invoice by idempotency key, and keys that stay valid for the whole retry window (up to 5.6 days with the config values). Both are open decisions in the README (11 and 12). Credit notes are still not built.

### 2026-12-01: what the lag report can show (after the review by a separate reviewer)

- Section 8 lists "Lag: closed-won to invoice issued, simulated pipeline against the baseline, split by ready at close and waited in the fix queue". That comparison carries no information: the ready group is zero by alignment of close times with the tick, the fix-queue group repeats the configured fix delays, and the baseline does not depend on readiness. The report now says so, drops the comparison and the chart, and keeps only the effect of faults on ready deals.

### 2026-12-01: detection reported on two clocks (after the review by a separate reviewer)

- Section 8 says "time to the first monitor alert and time to the first reconciliation finding". Both are now given from the start of the window and from the first affected invoice, because the first invoice can be hours after the start and a traffic-fed monitor cannot fire before it. The failure modes table gains the no-traffic row. The detection report also repeats the event over seeds and moves the outage window in 14-day steps. Each scenario is still one kind of event.

### 2026-12-01: the body made to describe what exists (after the review by a separate reviewer)

- Section 5.4 now lists the findings as built (deal and period, not key, for duplicates; the compared fields), section 5.2 says reconciliation does not join on the key, section 7 names the files and the validation module as they are (`corrections.csv`, `d2ilib/validation.py`) and says undetectable gaps are listed apart and not counted as misses, and section 8 lists the invariants that the code checks. Two checks that could never fire were removed from the invariant function. Earlier amendments above record each change on the day it was made.
