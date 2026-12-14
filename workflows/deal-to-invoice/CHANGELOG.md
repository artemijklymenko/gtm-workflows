# Change log

One entry per change, in the order the work was done. Counts are from code. Every number was produced by a run on the synthetic data, and the faults and gaps were injected by the same build.

## 1. Design page
Wrote `DESIGN.md` first and committed it alone, before any code: workflow diagram, eleven gate checks, builder and sender rules, failure modes, monitor signals, credit notes and mid-term changes (not built), the step to cut, open decisions.

## 2. Config, requirements, money
- Added `config.yaml` (every rule and threshold), `requirements.txt` (PyYAML, pytest, matplotlib), `d2ilib/config.py`, `d2ilib/money.py` (Decimal, half-up cents, floats refused).
- Tests: 4 passed.

## 3. CRM loader, input generator, record store
- Added `d2ilib/crm.py`, `d2ilib/generate_inputs.py`, `d2ilib/inputs.py`.
- Scope: 161 closed-won deals in the shared data, 35 with an accepted quote. The other closed-won deals have no quote.
- Checked the shared data before building on it: quote lines equal unit price times quantity times the unit factor on every line, and the quote totals rebuilt from the lines differ from the stated totals by at most 0.004 EUR, so the gate tolerance is 0.01 EUR. Two in-scope quotes have a blank payment term (natural gaps, not injected).
- Generator output at seed 7: 131 billing rows, 6 CRM edits, 98 answer rows.
- Tests: 14 passed in total. Same seed gives the same bytes; the committed files equal a fresh generation.

## 4. Readiness gate
- Added `d2ilib/gate.py`. First run on the data: 13 of 35 deals ready, 22 with failures, 28 failure rows.
- Tests: 25 passed in total.

## 5. Invoice builder and the oracle
- Added `d2ilib/builder.py` and `tests/oracle.py` (exact fractions, day-by-day period counting, shares no code with the builder).
- Tests: 183 passed in total (144 generated builder cases, all 35 shared deals).
- Mutation check: changing the proration divisor made 53 of 158 builder tests fail. Restored.

## 6. Finance stand-in
- Added `d2ilib/finance_stub.py`. Tests: 10 new.

## 7. Sender
- Added `d2ilib/sender.py`. Tests: 12 new.
- Mutation check: skipping the lookup after a timeout fails 3 of 12 sender tests. Restored.
- Performance change before the simulation: the sender keeps a set of open items and a sorted call-time list, so a run takes 0.2 seconds instead of seconds.

## 8. Reconciliation and monitor
- Added `d2ilib/reconcile.py`, `d2ilib/monitor.py`. Tests: 12 new.

## 9. Simulation
- Added `d2ilib/simulate.py` and `tests/test_simulate.py`.
- First run at default faults: 33 deals invoiced, 2 in the dead-letter queue (finance rejections), no invariant violation.
- Test fix: the test expected 38 fix-queue rows. The gate produces 28. The expectation was wrong, not the code.
- Proof that the pipeline does not read `answer/`: a source scan, a record of files opened during a run, and an identical run with the folder absent.

## 10. Chaos tests
- Added `tests/test_chaos.py`: seven profiles (six faults alone, all together) times six seeds, at the stress rates in config.
- First full run: 42 of 42 held, with no invariant failure. An ad hoc sweep of 60 seeds with all faults on also held (not kept in the repo).
- A check that each fault fired failed for the slow period on one seed (no timeout fell in the window). Fix: the stub counts calls made in the slow window and the test asserts on that.
- Two teeth tests first failed because they counted the "totals differ" message as a duplicate. The tests were fixed to count duplicates only.

## 11. Monitor series, scenarios, settings
- The monitor keeps its hourly values for the chart. Config gained a worker-stopped scenario and the small-sample limit.
- The slow window was widened to 2026-08-17 to 2026-08-31: at the default seed neither deal that closed in the first window was in the send path.

## 12. Finance-side error injector and validation
- Added `d2ilib/finance_errors.py`, `d2ilib/validation.py`, `d2ilib/vtext.py`; `VALIDATION.md` is generated.
- First run crashed on a deleted invoice (a None left in a list). Fixed.
- Result: gate caught 28 of 28 expected failures, 0 missed, 0 false alarms (a check of the code against its own generator, not an accuracy figure); reconciliation caught 315 of 315 injected errors, 0 false alarms. Four injected problems are invisible to the gate by design.

## 13. Reports, charts, one command
- Added `d2ilib/analysis.py`, `d2ilib/reports.py`, `d2ilib/charts.py`, `run.py`, `reports/`.
- Wording fix: the lag report first said the lag of deals ready at close is bounded by the 15-minute tick. The longest was 2565 minutes, a deal that closed during the outage. The text now says so.
- Wording fix: the detection report labelled 183 failed reconciliation read attempts as runs. They are retries at each tick.
- Run time of `python workflows/deal-to-invoice/run.py`: about 40 seconds.

## 14. Documents
- Added `README.md`, this change log, dated amendments to `DESIGN.md` (monitor definitions, reconciliation reads through the API, corrections and scenarios), and `tests/test_docs.py`.
- Reworded one phrase in `DESIGN.md` section 10 (a typo-level change).

## After the review by a separate reviewer

A separate reviewer that had not seen the build being made found the evidence weaker than the headline. The entries below are the fixes, one per commit, in order. Each gives the number before and after. Numbers marked "run" come from a run of the code in this folder.

## 15. D1: the chaos suite now tests the sender
- Before: 42 of 42 chaos runs held, against a finance stand-in that always honored idempotency keys. With the sender's lookup removed, 42 of 42 still held. With retries made unlimited so nothing was dead-lettered, 42 of 42 still held.
- Change: the matrix runs twice, against a stand-in that honors keys and one that ignores them (`honors` switch on the stand-in). The stand-in logs how each invoice came to be (a create request, or a duplicate delivery). New invariants when keys are ignored: the sender created no key twice, the extra invoices are exactly the duplicate deliveries, and reconciliation reports exactly those. New for both: no item goes past its attempt limit, reconciliation finds only duplicates and missing invoices that sit in a named queue, and the outage must drive items into the dead-letter queue. The invariant function was rewritten for this, and two checks that could never fire (a deal "in no named place", a key "in no queue") were dropped in the rewrite.
- After (run): 84 of 84 runs hold (42 per kind of finance). With keys ignored: 0 duplicates caused by the sender, 205 extra invoices from duplicate delivery, 205 of 205 reported by reconciliation (the state at this entry; the current figure is 213, see entry 29).
- Mutation tests, permanent: no lookup after an ambiguous result makes 12 of 12 chaos runs fail when finance ignores keys (lost response alone and all faults, 6 seeds each) and 0 of 6 fail when finance honors keys, which is pinned as a test because it is the limit of the first run. No dead-lettering makes 24 of 24 chaos runs fail (outage and all faults, 6 seeds, both kinds of finance).
- Tests: 288 before, 373 after (run).

## 16. D2: crash safety
- Before: killing the sender after the create call and before its local write gave 2 invoices for one key when finance ignores keys, and a replay recorded as "created" when it honors them. A whole-run replay against a surviving finance file gave 182 invoices from 91. The send queue lived only in memory, and `run_pipeline` deleted the finance file at the start of every run, so replay was never exercised.
- Change: the send queue is kept in SQLite (one row per item, one commit per change). An item is marked attempting before the create call and cleared when the outcome is known. On start, an item found attempting becomes ambiguous, so its first step is a lookup. A new item also starts with a lookup (`sender.lookup_before_first_send`), so a lost queue adopts what finance already holds. The stand-in marks a replayed response, so a replay is recorded as found by key. The stand-in writes its file atomically (temp file, then rename). `run_pipeline` no longer deletes finance state: each run gets a new folder, and a run given a `state_dir` resumes what is in it. A kill hook and `kills=[(point, n)]` model the process dying at `before_call`, `after_call` and `after_write`.
- After (run, tests in `tests/test_crash.py`, 34 new): at each of the three kill points, under both kinds of finance, with and without lookup-first, one invoice per key and no second create (12 cases); the killed item is recorded as found by key, not created. Whole-run kills (1 and 4 kills, no faults, both kinds of finance): same keys as a run with no kills, all invariants hold. Replay of the same day against surviving finance and queue: 0 created. Replay with the queue lost: 0 created under both kinds of finance; with lookup-first off and keys ignored it makes twice the invoices (a test pins this, it is the 182 from 91 case). A test that removes the attempting mark gives 2 invoices (keys ignored) and a replay recorded as created (keys honored).
- Cost: every first send is preceded by a lookup, so the sender makes about twice as many finance calls (error-rate denominators change). Chaos result with keys ignored: 209 extra invoices from duplicate delivery, 209 of 209 reported by reconciliation, 0 caused by the sender (run; the state at this entry, the current figure is 213, see entry 29), still 84 of 84 held. Detection numbers are unchanged (0.5 and 27.8 hours, 2.8 and 34.8 hours).
- Not made safe, and why: the gate, fix queue, expected-invoice table and reconciliation are in-process state of the simulation, rebuilt from the CRM side on every start; the tests do not kill them. A power loss during a commit relies on SQLite. The monitor's call history is not persisted.
- Tests: 373 before, 407 after (run).

## 17. D3: scope and the totals claim
- Before: 35 of the 126 in-window closed-won deals entered the pipeline. The other 91 were cut silently, so the headline was "13 ready of 35" (37.1 percent) and the fix queue was 22 deals with 28 rows. Invariant 3 was worded as "finance totals equal the CRM side" but compared finance with the builder's own output.
- Change: every in-window closed-won deal enters the pipeline. A deal with no accepted quote fails the gate with `no_accepted_quote` (owner role sales_ops). No correction exists for it in the simulation, so its row stays open (`gate.manual_only`). Close times are generated for the 91 as well, without changing the existing 35 (per-deal seed). A new gate check compares the deal amount with the quote's annual recurring value rebuilt from the lines, with `gate.deal_amount_check.tolerance_pct` in config, mode `warn`. The data README says the deal amount is annual recurring and that one-time fees are on quotes only, so a quote total is not expected to equal it; the check compares annual recurring values. Invariant 3 is reworded everywhere as "finance equals the schedule built from the quote". Small-sample limit raised from 20 to 50 deals.
- After (run): 126 deals in the window, 13 ready at close (10.3 percent), 113 in the fix queue: 91 with no accepted quote and 22 with a fixable gap. 119 rows: 91 `no_accepted_quote` and the same 28 as before. On the 35 with an accepted quote (small sample): the quote total differs from the deal amount by more than EUR 1 on 27 and by more than 10 percent on 21 (3 deals have a term other than 12 months, 23 have a one-time line; the review's example D00311 is a one-month term). Against the quote's annual recurring value: more than EUR 1 on 2, more than 10 percent on 0, above the 1 percent tolerance on 1 (D00219, 1.33 percent), which carries a warning. The check is set to warn, not block, and block or warn is listed as an open decision. The shared data ties quote and deal amount closely, not exactly, and not by the quote total.
- Side effects: the lag tables, the gate validation and the chaos matrix now run on 126 deals but report on the 35 that can be invoiced. The gate validation says that the 91 `no_accepted_quote` flags are a tautology.
- New tests: `tests/test_scope_amount.py` (6) and updated expectations in the simulation, generator and report tests.
- Tests: 407 before, 414 after (run).

## 18. D4: reconciliation compares more
- Before: reconciliation joined on deal and period and compared net, gross, customer and count, with a tolerance of 0.01 and a strict greater-than, so a 0.01 error passed. Not caught: a changed currency, VAT rate, VAT amount (with net and gross untouched), legal entity, VAT ID, period dates, invoice date, due date, or a status set to void. Validation: 315 of 315 injected errors caught, from 5 kinds of error, one per deal.
- Change: reconciliation also compares VAT, VAT rate, currency, legal entity, VAT ID, period start and end, payment terms, the invoice date of later periods and the due date. A void or cancelled invoice counts as missing (`reconciliation.inactive_statuses`). Amounts are compared exactly (the tolerance key is gone). Injected errors are now one per invoice instead of one per deal, in 14 single kinds plus two overlapping patterns (two errors on one deal; +10.00 on one invoice and -10.00 on another of the same deal).
- After (run): 1128 of 1128 injected errors caught, 0 missed, 0 false alarms, over 21 runs. 113 known findings that were not injected are the rejected invoices in the dead-letter queue (unchanged). Silent failures (deleted or voided, reported as missing from no queue): 126 of 126.
- Limit stated, not fixed: reconciliation takes its expected values from the builder, so a wrong builder passes it. A test (`test_a_wrong_builder_passes_reconciliation_and_only_the_oracle_catches_it`) makes every invoice 3 percent too high: reconciliation gives 0 findings and the oracle catches it on 35 of 35 invoiced deals. Switching reconciliation to the oracle was not done, because the oracle works in exact fractions and has no per-invoice cent amounts, so the comparison would need a tolerance. Not compared: invoice lines, PO number, billing contact.
- Tests: 414 before, 418 after (run).

## 19. D5: the gate and the builder
- Before (run on the previous commit): payment terms "abc", "-5", "9999" and "0" all passed the gate (4 of 4). "abc" raises ValueError in the builder, and a term of 0 raises a decimal division error; nothing isolated one deal, so either would stop the whole batch. A VAT ID of "fr123456789" or " FR 123 456 789" failed as `bad_vat_id_format` (2 of 2 false alarms).
- Change: two new gate reasons, `invalid_payment_terms` and `invalid_term` (owner sales_ops), for a value that is not a whole number within `gate.payment_terms_days` and `gate.term_months` (1 to 365 and 1 to 60, assumptions). A blank keeps `no_payment_terms` and `no_term`. VAT IDs are normalised (all whitespace removed, upper-cased) before the format check, and the invoice carries the normalised ID. The simulation gates and builds each deal on its own: an exception in either becomes a `gate_error` or `build_failed` fix row (owner sales_ops, no simulated correction) and the deal stays in the fix queue with nothing half built.
- After (run, `tests/test_gate_hardening.py`, 35 tests): 10 bad payment-term values and 6 bad term values fail the gate with their own reason; 5 good payment-term values pass; 6 spellings of one VAT ID pass and a malformed or wrong-country one still fails; an injected error in the builder or in the gate for one deal leaves the other 34 deals invoiced and all invariants holding. The default run is unchanged: the same 13 ready and 28 rows on the 35 deals with an accepted quote.
- Not done: dots and hyphens in a VAT ID are not stripped. The bounds are not learned from data.
- Tests: 418 before, 453 after (run).

## 20. D6: idempotency key and payload
- Before: the stand-in compared 5 fields (deal, customer, net, gross, period number) when a key came again, so a changed entity, lines or period start with the same totals was replayed without a word (0 of 8 such changes noticed, run on the previous commit). A re-quote on an invoiced deal got a new key (`deal:quote:period`) and so a second invoice for the same period. The expected invoice was frozen at ready and no CRM change after that was looked at: the send used the frozen payload. Nothing stated that lookup by key is an API capability the design needs, or how long keys must last.
- Change: the stand-in stores and compares a SHA-256 hash of the whole payload; a reused key with any difference is rejected (`idempotency_key_reused_with_different_payload`, goes to the person-owned dead letters). The sender refuses to enqueue a second key for a deal and period it already holds, and the pipeline sends that deal to the fix queue as `requote_after_invoice` (owner finance_ops). The pipeline gates and builds the deal again just before each create call (not before a lookup) and compares the rebuilt payload hash with the frozen one; a difference, a failed gate or a changed quote stops the item (`changed:<reason>`, label `dead_changed`, never redriven) and opens one `changed_after_ready` row per deal. Lookup-by-key and key retention (up to 5.6 days, computed from config) are open decisions 11 and 12.
- After (run, `tests/test_key_payload.py`, 18 tests): 8 of 8 payload changes with the same totals are rejected; 3 of 3 post-ready edits (entity renamed, entity removed, price edited) stop the send with 0 invoices created from the frozen payload and 34 of 34 other deals invoiced; a requote after invoicing creates 0 new invoices and opens 1 fix row; a requote while queued stops all the old items. A test with the send-time check removed shows the frozen invoice created under the old name. The default run is unchanged.
- Not done: a change after an invoice exists in finance, or to a future period that finance already holds (all periods are created at close), is not watched. The credit note path is not built.
- Tests: 453 before, 471 after (run).

## 21. D7: the lag report
- Before: LAG.md compared the pipeline with the assumed manual baseline for two groups: ready at close 0.00 / 0.01 days against 6.00 / 15.00, and waited in the fix queue 2.29 / 4.38 against 8.00 / 16.00. The README set the ready figure beside "6.00". The explanation said a deal waits for the next tick. Chart: one ECDF per group.
- Why that was wrong: close times are generated on :00, :15, :30 and :45 (126 of 126 on the tick) and the tick is every 15 minutes from midnight, so the gate and the first send run in the tick of the close, and processing time is zero by assumption. The ready-deal lag is zero by construction. The fix-queue lag is the configured fix delay. The baseline is drawn independently of readiness, so the 6 against 8 days between the groups is chance.
- Change: the ready-deal cell is out of the comparison and out of the README sentence that set it beside 6.00. LAG.md opens with what it can and cannot show, gives the pipeline lag by group (all three groups marked small sample, the limit is now 50 deals), counts how many ready deals have a lag of exactly 0 (9 of 13 in the default run, 13 of 13 with no faults, run) and how many were delayed by faults (3 of 13, longest 2565 minutes; 44 of 273 ready-deal runs over 21 runs), and shows the baseline once, for all 35 deals, apart from the pipeline figures. The lag chart and its code were removed. A test moves one close time 7 minutes off the grid and shows an 8 minute wait, which pins the explanation.
- After: the report shrank. The only figure that is not set by config is the effect of faults on ready deals.
- Tests: 471 before, 472 after (run).

## 22. D8: detection rests on one event
- Before: DETECTION.md and the README said the monitor flagged the outage 0.5 hours after the first affected invoice and the reconciliation 27.8 hours after. That clock starts at the first affected invoice, 8.5 hours after the outage began, when there was no traffic and so nothing to detect. One deal's 13 invoices at one seed.
- Change: both clocks are reported. Run on the default seed: the monitor fired 9.0 hours after the outage began (0.5 after the first affected invoice) and the reconciliation 36.2 hours after (27.8 after). The report states that the scenario is a single event and repeats it. Over the default seed and 20 more seeds the numbers do not move (21 of 21 runs have the same deal ready in the window), which is stated as one event repeated, not as evidence. Moving the same 36-hour window in 14-day steps (20 windows): 1 of 20 had any invoice ready inside it (monitor 2.0 hours after that invoice and 13.0 after the window start), so 19 of 20 windows had nothing that could fire. Worker stopped: 17 of 21 runs had traffic, the monitor fired 2.0 to 2.8 hours after the first affected invoice (4.0 to 58.0 after the window start) and the reconciliation 12.2 to 35.8 hours after. An alert after the window plus 3 days is no longer counted as detection of the window. The no-traffic blind spot is a row in the failure modes table in `DESIGN.md` and a sentence in the README.
- Not done: a heartbeat or a synthetic call that would detect an outage with no traffic is not built.
- Tests: 472 before, 473 after (run).

## 23. D9: smaller items
- Before: the README had no open decision on very short billed periods and no mention that every future-period invoice is created in finance at close. SUMMARY.md listed "gate: caught: 28" with no note that the count checks the code against its own generator. The README had no section on what a real hand-off adds, and no word on CI. DESIGN.md still described the old key and join, the old file names and the two invariant checks that could never fail.
- Change: new open decision 13 (minimum billed period) and a "What was cut" entry on creating all invoices at close, with the consequences for numbering, voiding and changes. A new section, "What a real hand-off has that this does not" (amendments and re-quotes, finance-owned schedules and numbering, key expiry, master data, real tax). READINESS.md gets an "Invoice periods" section. SUMMARY.md carries the tautology note. The README says the folder is not in the repo's CI file and will be added at integration. DESIGN.md body brought in line with the code.
- After (run): shortest billed period 3 days (EUR 4469.04, D00367); worked one-day stub D00193 quarterly, EUR 3839.28 over 5 invoices; 89 invoices in finance at the end of the default run, 56 dated in the future, up to 13 for one deal. The 28 of 28 gate count stays labelled as a check against the generator.
- Also recorded: the two invariant checks that could not fail (dead in every mode) were removed in D1, not here.
- Tests: 473 before, 474 after (run), plus 6 new keys in the README number check.

## 24. Wording: who the reviewer was
- Before: the README, DESIGN.md and this log said "the independent review" or "an independent review".
- Change: the same words as the root README: a separate reviewer that had not seen the build being made. Nothing more is claimed about the reviewer. No test required the old words (the test that requires "not blind and not independent" in VALIDATION.md is about the data, and is unchanged).
- Tests: 474 before, 474 after (not re-run for this entry alone; the full run is in entry 31).

## 25. Open decision 4: the 8-hour backoff cap is never reached
- Before: open decision 4 said "15 minutes doubling to 8 hours". With 6 attempts there are 5 waits, and the 480-minute cap in `config.yaml` is not reached.
- Change: README and DESIGN.md give the waits (15, 30, 60, 120, 240 minutes) and say the cap does nothing at this setting. Two new lines in `reports/SUMMARY.md`, computed from `config.yaml`: the retry waits and the cap. The README number test checks both.
- Tests: 474 before, 474 after (the README number test gained two keys).

## 26. The step to cut is on by default, and it causes the one-day stub
- Before: README and DESIGN.md named first-period proration as the step to cut, and did not say that the default config leaves it on for monthly and quarterly billing, or that it is the source of the one-day stub invoice in open decision 13.
- Change: both facts are stated in the README (the "one step to cut" line, decisions 2 and 13) and in DESIGN.md (section 11 and section 12, item 2), with the decision marked as the owner's. No code or config changed.
- Tests: 474 before, 474 after (not re-run for this entry alone).

## 27. Run times as measured ranges, and the CI note
- Before: entry 13 of this log says that `run.py` takes about 40 seconds. That was the figure at that entry and is kept as history. The README gave no run time. The README also still said that this folder is not in the repo's CI file, which stopped being true when the integration branch added a job for it.
- Change: the README gives measured ranges: `run.py` 75 seconds to 2 minutes 16 seconds, the tests 2 minutes 55 seconds to 4.5 minutes, on shared machines (75 seconds and 2 minutes 55 seconds from one run on the integration branch, 2 minutes 16 seconds and 3.5 to 4.5 minutes from another run on a different machine). The CI note now says the job exists. The test that required the old CI sentence now requires the new one.
- Tests: 474 before, 474 after.

## 28. DESIGN.md lists all 13 open decisions
- Before: DESIGN.md section 12 listed 7 open decisions and the README listed 13.
- Change: items 8 to 13 are copied into DESIGN.md section 12 with the README's wording, and a line says that items 1 to 7 are shorter in DESIGN.md.
- Tests: 474 before, 474 after (not re-run for this entry alone).

## 29. The duplicate-delivery count: 205 and 209 are older states, 213 is current
- Before: entries 15 and 16 above give 205 and 209 extra invoices from duplicate delivery with keys ignored, and a reader could take them for the current figure.
- Change: both are marked as the state at their entry. The current figure is 213 extra invoices, all 213 reported by reconciliation (`reports/SUMMARY.md`). The count moved as the sender and the matrix changed. No generated report carries 205 or 209.
- Tests: 474 before, 474 after (not re-run for this entry alone).

## 30. The ready-deal numbers sum to 13
- Before: the README said that 9 of the 13 ready deals were invoiced in the tick of the close and that 3 were delayed by faults. That is 12. `reports/LAG.md` says the thirteenth was not issued (a finance rejection), and the README did not.
- Change: the README says it, and the sentence gives the sum (9 invoiced in the tick, 3 delayed, 1 rejected). A new line in `reports/SUMMARY.md` carries the count of ready deals not issued by the end (1, one seed). The README number test checks the key.
- Tests: 474 before, 474 after (the README number test gained one key).

## 31. VALIDATION.md: two different checks, and why only one has a tolerance
- Before: VALIDATION.md said that reconciliation compares amounts exactly with no tolerance. The chaos test that compares finance with the oracle allows half a cent per quote line. A reader took that as a contradiction.
- Change: a new line in the limits section of VALIDATION.md (written by `d2ilib/vtext.py`) says they are two different checks. Reconciliation compares finance with the builder's own cent amounts, invoice by invoice, and a cent is a finding. The chaos test compares the total net of an invoiced deal with the oracle's exact total, and the builder rounds each line to the cent, so the sum of rounded lines can differ from the exact total by up to half a cent per line. The tolerance belongs to the second check only.
- After (run), on the tree after entries 24 to 31: 474 tests passed in 3 minutes 15 seconds, `run.py` took 1 minute 18 seconds, and `git status` was clean after both.
- Tests: 474 before, 474 after.

## 32. README first screen for a non-engineer (6 December 2026)
- Moved: the plain summary, a short Limits block (placed above the diagram so the main limits stay inside the first 30 lines), the workflow diagram and a five-bullet "What it found" now come first. The eight long statistics bullets moved unchanged (with a few terms explained in plain words) to the new `FINDINGS.md`. The closing line about the AI coding assistant was removed from this README, since it is stated once in the top-level README. A link to `VALIDATION.md` and to the top-level section "What this is and is not" replaced any need to repeat the answer-key caveat here.
- Reworded: three long "What breaks" bullets were split into shorter paragraphs without dropping a fact. Terms (idempotency key, dead-letter queue, oracle) are explained where they first appear lower down. No number changed.
- Doc tests changed in `tests/test_docs.py`: the number test now reads the README and `FINDINGS.md` together; the rule that the README ends with the AI-assistant line is replaced by rules that the first 30 lines hold the Limits block with the synthetic, stand-in and not-tax-advice statements, that the runbook link is in the first 12 lines, that the diagram comes before "What breaks", and that the AI-assistant line is absent.
- Tests: counts unchanged.

## 33. README accuracy pass (6 December 2026)
- Reworded: the opener no longer promises a same-day alert and explains the readiness gate, idempotency key, dead-letter queue and reconciliation in plain words. The Sender row no longer says a retry cannot make a second invoice: it says what holds when finance honors keys and what the sender itself does when it does not. The Limits block again says that the faults and gaps were injected by the same build that detects them.
- Added to "What it found": the one-outage detection result (9.0 hours, 8.5 hours, 19 of 20 windows, 36.2 hours), the 126, 35 and 13 deal counts with the 91 deals that have no quote, and the finding that duplicate protection depends on finance honoring keys. The sections follow the shared page order: summary, Limits, diagram, What it found.
- Doc test changed in `tests/test_docs.py`: it now pins the heading order (summary, Limits, diagram, What it found, How the parts work), that the glossary link sits in Limits above the diagram, that the injected-by-the-same-build limit is in the first 30 lines, that "Limits in short", "same-day alert" and "cannot make a second invoice" are absent, and that the honors-keys finding is in "What it found".
- Tests: counts unchanged. No number changed.

## 34. Final accuracy pass (6 December 2026)
- Reworded: the diagram label "Same-day alert and runbook" is now "Alert and runbook" in `README.md` and `DESIGN.md`, because the one outage tested was first alerted 9.0 hours after it began and in 19 of 20 windows nothing could fire (`FINDINGS.md`). In `DESIGN.md`, the third business question and the monitor note now say the design aims for same-day detection and state what the one tested outage showed.
- Reworded: the README opener says the reconciliation finds missing and duplicate invoices, and invoices that differ from what the builder expected, because it takes its expectation from the builder and cannot see a wrong invoice formula.
- No test changed. No number changed.

## Company rename
Renamed the invented company; the earlier name turned out to belong to a real business.

## README restructure (14 December 2026)
- Moved the engineering detail (sender safety, what broke, what was cut in full, the real hand-off list, tests, reports, decisions in full) from the README to `ENGINEERING.md`. The README went from 4,186 to under 1,500 words. The doc tests read both files.
- Changed the `headline_result` in `build.yaml`: the old one counted 13 ready deals of 126 without saying that 91 have no accepted quote in the generated data. The new one says so, and leads with the 84 of 84 fault runs. No number or code changed.
- Added an "In short" section to the README, pinned by a doc test.
