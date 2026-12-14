# Change log

One entry per piece or fix, in the order the work was done. Numbers come from the code at the time of the entry.

## 1. Design page
`DESIGN.md` written first, alone in its commit, before any code. Workflow diagram, stages and reason codes, matching and suppression rules, how the relationship is planted, failure modes, one-rule-change method, the step to cut, open decisions.

## 2. Config, generator and its tests
- Added `config.yaml` (pipeline rules and thresholds), `generator_config.yaml` (what is planted; the pipeline never reads it), `routing/{common,config,generate}.py`.
- The generator reads `data/out/*.csv`, never writes to it, and writes `inputs/` (signals, account domains, do-not-contact flags, leave calendar) and `answer/signals_truth.csv`. Fixed seed.
- First run: 9,662 rows. Planted kinds: 8,153 random, 588 non-account, 476 tied to a real deal, 400 burst, 45 do-not-contact extras. 275 stale. 690 second reports of an event.
- Tests: 9 passed. Two runs give identical files; the shared tables are byte-identical after a run; the signal file has no answer columns; every tied signal is on the deal's account and 3 to 40 days before its created date; only the planted types are tied; each kind of mess is present; bursts are 20 signals on one day.
- Fixed before the first commit: site-analytics rows for an account with no domain had no identifier at all (100 rows in the first run, 21 after the fix, which are the planted malformed ones plus a few).

## 3. Intake and validation
- Added `routing/context.py` (reference data, every lookup takes a date) and `routing/intake.py`. Eight reason codes: `unknown_feed`, `missing_type`, `unknown_type`, `feed_type_mismatch`, `bad_timestamp`, `arrival_before_event`, `no_company_identifier`, `duplicate_signal_id`. The design page listed seven; `missing_type` was split from `unknown_type`.
- Tests: 13 passed. One per reason, a domain alone is enough, row numbers are kept, a rejected first use of an id does not block the id.
- First pipeline run on the generated rows: 9,657 in, 204 rejected, of which 21 are `no_company_identifier`.

## 4. Entity matching
- Added `routing/matching.py`: normalisation, name score from the standard library string similarity, the confidence rule in the design page, a queue for anything not sure.
- Tests: 14 passed. Suffixes, case, spacing, typo, dropped word with and without a domain, a name that fits two accounts (queued, candidates listed), a domain that disagrees with the name, domain only, not an account, an account created after the signal, exact name against a near-identical sibling.
- What broke on the first run: candidates were kept by a cheap upper bound, not by the real score, so names scoring 0.55 to 0.70 were queued as `low_confidence` (400 of the 625 queue items were companies that are not accounts). The score floor is now applied to the real score. Queue 625, unmatched 439.
- What broke next: 73 signals with an exact account name (43 clean, 18 with a legal suffix, 12 reformatted) were queued as `close_second`, because another account name was within 0.08. A name that is identical after normalisation to exactly one account now matches whatever the gap. Queue 548 after the change. `DESIGN.md` amended.

## 5. Dedupe and suppression
- Added `routing/dedupe.py` and `routing/suppress.py`. Dedupe works in arrival order and compares a signal with the signals that were kept, never with other duplicates. Five suppression rules, first one that fires wins: do-not-contact, existing customer, open deal, too old, recently alerted.
- Tests: 16 passed, all edges worked out by hand: exactly 48 hours is a duplicate and 48 hours and one second is not; a burst of twenty keeps one; a customer from the close date until the churn date; a deal closing on the arrival date still counts as open; exactly 14 days old is not too old; alerted 14 days ago still suppresses and 15 days ago does not.

## 6. Scoring, routing, alert text
- Added `routing/scoring.py`, `routing/route.py`, `routing/alerts.py`. Score is type points times a freshness multiplier, plus fit, plus stacking. Routing picks the owner, then the covering AE with the fewest alerts that day, then the manager, else `unrouted`. The cap is per receiving rep per calendar day. Overflow goes to a digest delivered the next weekday.
- Tests: 28 passed (scoring 16, routing 9, alert text 3). Score worked out by hand (40 + 14 = 54), the threshold edge, stacking inside and outside the window and its cap, a stale signal does not stack, owner on leave or left, a tie goes to the lower rep id, no cover goes to the manager, nobody available is `unrouted`, a blank owner uses the segment pool, the fourth alert in a day with a cap of 3 is a digest, Friday and Saturday digests go out on Monday.

## 7. The pipeline joined, outcome states and CRM-shaped files
- Added `routing/pipeline.py` (stages in arrival order, one decision per row), `routing/outcomes.py` (state machine and the simulated rep response), `routing/crm.py` (signal log, task, account note, alerts, reject file, queue, unmatched, unrouted).
- First joined run, 9,657 rows in: intake removed 204, matching 987 (548 queued for a person, 439 not accounts), dedupe 997 (466 across feeds, 531 inside one feed), suppression 5,369 (open deal 3,454; existing customer 962; recently alerted 662; do-not-contact 206; too old 84), scoring 845 below threshold. 1,256 alerts: 1,246 instant, 10 digest items. Run time about 1 second.
- Tests: 18 passed. Every signal ends in one place; stage counts add up; side files match the counts; no alert goes to a person who is away; the cap holds; overflow becomes a digest dated the next weekday; a small world gives the expected reason code for each signal; two runs give identical decisions and text; outputs are byte-identical on a second write.
- The answer file: a test hooks `open` and fails on any access to `signals_truth`, `generator_config` or an `answer/` path while the pipeline and the CRM writer run. A second test runs everything on a copy of the inputs with no answer folder anywhere near and compares every output file by hash. A third test fails if any module except the generator names those files.
- The simulated rep response model is for exercising states only. No real rep saw an alert. Its probabilities are fixed in config and nothing else feeds it. Tests cover acted, dismissed with a reason, expired, a digest start, the cut-off at the end of the data, and the allowed transitions.

## 8. No-look-ahead mutation test
- Added `routing/lookahead.py` and `tests/test_no_lookahead.py`. At three cut-offs (2026-03-15, 2026-06-30, 2026-09-15) everything dated after the cut-off is changed, not removed: future accounts are renamed and re-owned, future deals get other dates and outcomes, deals closing later flip won and lost, churn and do-not-contact dates move, new flags appear, leave periods change, a rep is marked as left, and later signal rows become garbage. Every decision and alert text dated on or before the cut-off must be identical.
- Result: 0 decisions differ at each of the three cut-offs. The mutation changes more than 100 rows each time.
- The check has teeth. Three leaky variants fail it: a customer flag from end-of-data deal outcomes, matching that can see accounts created later, and a do-not-contact rule that ignores its effective date. Each makes decisions before the cut-off move.
- Limit: account fields (field workers, tooling) have no history in the shared data, so they cannot be mutated by date.

## 9. Backtest
- Added `routing/backtest.py`. Decisions come from the pipeline (causal). The evaluation looks forward from each decision: did the account open a new-business deal (expansion deals excluded) in the 60 days after the arrival date? Alerts after 2026-10-01 are left out because their window is cut off by the end of the data. Comparison accounts: same date, same fit band, known, not a customer, no open deal, not do-not-contact, not alerted in the last 14 days. The shuffle test draws the same number of accounts at random from that pool 2,000 times.
- Tests: 11 passed. Hit edges (created on the day is not a hit, day 60 is, day 61 is not), expansion excluded, interval values, a hand-worked group (1 alerted, 1 hit; 3 comparison accounts, 1 hit; lift 3.0), a recently alerted account is not a comparison account, membership of the pool does not depend on deals created after the day, random choice gives lift near 1 and an ordinary p value, a group chosen for its outcome gives a tiny p value, the run is deterministic.
- First run, no tuning afterwards. Alerts in the window: 997 of 1,256. Whole rule: 427 of 997 alerted accounts opened a new deal (42.8%), against 33.9% for comparable accounts; lift 1.26; chance gave at least 427 in 1 of 2,001 shuffles. By trigger type: new_hire 131 of 199 (lift 1.70), job_advert 57 of 107 (1.59), partner_post 19 of 47 (1.15, p 0.27), company_news 16 of 45 (1.18, p 0.26), web_visit 204 of 599 (1.04, p 0.26). Web visits are 60% of the alerts.
- Run time of the backtest: about 6 seconds.

## 10. Volume and monitor checks
- Added `routing/volume.py` (alerts per rep per calendar day at each stage, and the cap at several values) and `routing/monitor.py` (feed stopped, low or doubled; match drift; cap hit; unrouted), with tests on made-up series. No monitor job runs.
- Tests: 14 passed. Stage arithmetic, rep-day counts (8 AEs x 365 days = 2,920), a higher cap never sends more to the digest, a feed that stops, runs low or doubles, no flag before 28 days of history, match drift, cap hit two weeks running, a quiet feed needs a longer silence.
- First run of the table, per rep per day (2,920 rep-days): matched 8,466 items (mean 2.90, p95 6, max 29); after dedupe 7,469 (2.56, 6, 11); after suppression 2,101 (0.72, 2, 5); after scoring 1,256 (0.43, 2, 5); after the cap 1,246 individual and 10 digest items. At cap 3 only 9 rep-days overflow. At cap 1, 251 items (20%) go to the digest on 205 rep-days. The cap of 3 almost never binds on this data.
- What broke: the first monitor rule flagged a feed as doubled on any day above twice its median, and as stopped after two empty days. Quiet feeds (a median of 1 or 2 a day) fired 20 to 38 times a year on ordinary noise: 20 doubled flags for one feed, 14 stopped flags for another. The rule now needs the rise to be 3 square roots of the median above the median, and a quiet feed needs enough silent days that 8 events were expected. After the change: 46 doubled flags across the six feeds, none stopped. Nineteen of them are on the website feed, which is where the 20 planted bursts are. `DESIGN.md` amended.

## 11. One command: reports, charts, CRM-shaped files, validation
- Added `run.py`, `routing/{reports,charts,whatif,validation}.py`. `python workflows/buying-signal-routing/run.py` generates the signals, runs the pipeline, writes `out/` (eight CRM-shaped files), `reports/PIPELINE_REPORT.md`, `reports/BACKTEST.md`, `reports/VOLUME.md`, four charts and `VALIDATION.md`. Run time about 25 seconds. A second run leaves the working tree unchanged (text files; PNG bytes can differ between matplotlib versions).
- Tests: `tests/test_regression_reports.py`, 6 more: headline counts pinned; backtest counts pinned and the planted strong types seen, the noise types at chance; every markdown file has no em dash and no first person; every chart is referenced and every reference exists; `run.py` regenerates every text file in the folder with identical bytes.
- Validation against the answer file, first run, no changes made afterwards to any rule: intake 204 of 204 planted defects rejected with the planted reason, 0 unplanted rejects. Matching: 8,466 auto-matched, 8,170 right, 290 to a wrong account and 6 for a company that is not an account (96.5% precision); the wrong ones are website rows with a wrong domain and no name. 548 queued for a person, 439 unmatched. Duplicates: 457 second reports found, 155 missed (100 with event times more than 48 hours apart, 55 whose first report never reached dedupe), 6 linked to the wrong event. All 20 bursts left exactly one signal after dedupe. Suppression: 0 errors in either direction when the match was right; the errors all follow a wrong match. Routing: no alert to an away owner.
- Backtest ranking: new_hire and job_advert found (shuffle result at the minimum, 0.0005). partner_post (planted at 5%) is not separable from chance. company_news and web_visit sit at chance, as planted. The order of the three planted types is the planted order.
- What the validation showed about the design: the type points put web_visit first (45) and job_advert fourth (30, so it never alerts alone). 60% of alerts are web visits, with a lift of 1.04. Of 177 job_advert signals tied to a real deal, 34 became alerts. No point was changed. The one-rule demonstration (web_visit 45 to 25) is in `reports/BACKTEST.md` and is not applied.
- What broke: the first validation counted 163 distinct events merged by mistake. Most follow a wrong account match (a website row with a wrong domain lands on another account and is merged with that account's own visit). The table now separates them from merges on the true account.
- Correction, 2026-12-01 (added in entry 23; the lines above are left as written): the first bullet of this entry says validation was run with no changes made afterwards. That is not accurate for matching. The two matching fixes in entry 4 (the score floor applied to the real score, and an exact name winning over a near sibling) were found by reading counts and queue contents against the answer file, so the matching rule was shaped by it. The type points, the alert threshold, freshness, fit and stacking were not changed after the answer file existed.

## 12. README, final checks
- Wrote `README.md` with the facts first (synthetic, planted by the same build, no real rep, nothing connected), what the build found, the workflow, how the evidence is built, validation, "What breaks, and how it was found", "What was cut", "Open decisions (owner to confirm)" and the closing line. Added `tests/test_readme.py`: the three required sections and the closing line as its own last paragraph, the word synthetic near the top, and every number of three digits or more in the README must appear in a generated report, the validation page, this change log or the config.
- Final run: 145 tests passed in about 70 seconds. `python workflows/buying-signal-routing/run.py` takes about 25 seconds and leaves the working tree unchanged. `python -m pytest data/tests -q`: 48 passed, shared data untouched.

## 13. Review fix 0: the README number check
- An independent review of the build found the plumbing sound and the effect test weak (entries 14 to 27 answer it, in the order of the review). Before any prose changed, the README number check was made stricter, so that every later edit is held to it.
- Before: a three-digit number in the README passed if the same digits appeared anywhere in a generated file, in this change log or in the config, as part of any longer number. After: every number of two digits or more, and every decimal, must appear as the same whole number in `reports/*.md`, `VALIDATION.md` or `config.yaml`. The change log no longer counts. A short list of history numbers (163, 400, 625, 73, 38, 3.12) is allowed by name in the test. The design page gets the same check, with 600 and 73 allowed.
- What the stricter check found at once: three README numbers that had been rounded by hand (0.22 for 0.2214, 0.43 for 0.430, 2.90 for 2.899). They now read as the reports print them.

## 14. Review fix 1: the backtest measures the generator
- Review finding: the whole-rule lift of 1.26 is the generator's own setting expressed as a ratio. A signal that the generator placed before a real deal (a tied signal) is placed 3 to 40 days before it, and the outcome window is 60 days, so every tied alert hits.
- Before: README, `reports/BACKTEST.md` and `VALIDATION.md` presented the lifts of 1.26 (whole rule), 1.70 (`new_hire`) and 1.59 (`job_advert`) as what the backtest found.
- After: `VALIDATION.md` section 6 has a generated table that splits the 997 alerts in the window into tied and not tied, per type and overall (`validation.tied_split`). 141 are tied and 141 of 141 opened a deal. The 856 others: 286 opened a deal (33.4%) against 32.5% for matched comparable accounts, lift 1.03, shuffle result 0.2799. Without their tied alerts `new_hire` falls from 1.70 to 0.87 and `job_advert` from 1.59 to 1.13. The arithmetic check gives 419 of 997 (42.0%) against 427 observed (42.8%).
- `reports/BACKTEST.md` has a section "What the backtest shows, and what it does not", and the README says the same in its first findings bullets. What it shows: the measuring code recovers a planted effect, ranks the types in the planted order and finds no effect in the noise types. What it does not show: that the rule picks better accounts.
- Tests: 2 more, in `tests/test_review_fixes.py` (tied alerts all hit and the split adds up; no type is above chance without its tied alerts).

## 15. Review fix 2: the scoring threshold does not discriminate
- Review finding: alerted account-days opened a deal as often as signals that cleared suppression and scored below the threshold.
- Before: no such comparison. `DESIGN.md` section 8 named the stacking bonus as the step to cut, for upkeep cost and not for evidence.
- After: `reports/BACKTEST.md` has "Does the scoring threshold add anything?", from `backtest.alerted_vs_cleared`. Alerted: 427 of 997 (42.8%). Cleared suppression, below the threshold, not alerted: 291 of 668 (43.6%). Difference minus 0.7 points; label shuffles give 0.6277 in favour of alerted and 0.4208 the other way. By type, below-threshold `new_hire` (28 of 39) and `job_advert` (123 of 200) do better than the alerted ones (131 of 199, 57 of 107).
- The README says the scoring step shows no gain over alerting on everything that clears suppression. `DESIGN.md` section 8 and the README now recommend the scoring threshold as the step to cut, with stacking going with it. Not the cap (it binds on 9 rep-days) and not suppression (it does most of the work). Limit stated: the generator ties planted signals to deals by type only, so fit, freshness and stacking cannot show a gain in this data. A recommendation for the owner. No config value changed.
- Tests: 2 more (the comparison counts by hand; the two groups cover every account-day that cleared suppression exactly once).

## 16. Review fix 3: noise blocks the useful signals
- Review finding: the highest-weighted type is the noise type, and its alerts block the planted signals through the 14-day recently-alerted window.
- Before: `VALIDATION.md` followed only first reports of tied signals through the stages (421 of them, 152 alerted) and did not say what blocked the rest.
- After: `VALIDATION.md` section 6 has "What happened to the planted signals" (`validation.planted_fate`), covering all 465 tied signals that reached the pipeline, second reports included. 154 became alerts (33.1%). 126 fell below the threshold, 89 were suppressed as recently alerted, 23 went to the ambiguous queue, 36 and 3 were removed as duplicates, 15 were too old, 11 do-not-contact, 8 on an open deal. Of the 89 blocked, 56 sat behind an earlier `web_visit` alert, and none of those 56 earlier alerts was tied to a deal.
- The README weak-spot text carries one sentence with these numbers. No rule or weight changed.
- Tests: 1 more (every tied signal is counted once; every block has an earlier alert).

## 17. Review fix 4: the volume headline
- Review finding: the maximum of 29 items on one rep-day is a burst and the 3 after the cap is the cap value. The mean treats weekends as working days. Alerts are uneven across reps. Suppression, not the cap, does the work.
- Before: `reports/VOLUME.md` showed one stage table (matched 2.899 mean and 29 maximum, alerts 0.430 and 5, after the cap 0.427 and 3) and the README said the busiest rep-day fell from 29 to 3.
- After, all from `volume.extras`: the maximum before the cap (5, by owner and by receiving rep) next to the capped 3, with the note that 3 holds by construction. The busiest rep-day (R09, 2026-11-13) holds 29 items, 20 of them one type on one account; after dedupe that rep-day has 8, and the highest rep-day after dedupe is 11. 20 account-days have 10 or more signals of one type; they hold 397 matched items (4.7%), and without them the matched mean is 2.770 and not 2.899.
- Per rep: 239 alerts received by the busiest rep and 98 by the quietest (236 and 105 on own accounts). Weekdays against weekends: 373 of 1,256 alerts (29.7%) arrive on a Saturday or Sunday; over 261 weekdays the mean is 0.602 per rep-day against 0.430 over 365 calendar days (4.055 against 2.899 for the baseline). If weekend alerts waited for Monday the most on one rep-day is 7, and 28 of 2,088 rep-weekdays are above 3. Share of the reduction: suppression 74.5% of the reduction from matched items to alerts (63.9% from all rows), dedupe 13.8% and scoring 11.7%, the cap 0.0%. The cap moves 10 alerts into a digest on 9 rep-days.
- The 2.899 baseline is marked as an assumption in `VOLUME.md`, the README and `DESIGN.md` (section 1 item 2 is a premise, not a measurement). Weekend handling is added to the README "What was cut", to the open decisions in both documents.
- Tests: 5 more (pre-cap maximum next to the capped one; weekdays plus weekends equal the stage totals; shares of the reduction add up; the busiest rep-day is a burst; the per-rep table covers every alert).

## 18. Review fix 5: matching, by feed and at alert level
- Review finding: the headline precision of 96.5% hides a feed that is much worse, the wrong-account share of alerts is higher than of rows, and the queue is a workload.
- Before: README gave 8,466 auto-matched, 8,170 right, 96.5% precision, and 548 queued.
- After, `VALIDATION.md` section 2 has "Matching by feed" (`validation.match_by_feed`): website feed 3,105 of 3,398 right (91.4%); the other five feeds 99.8% to 100.0%. At alert level 67 of 1,256 alerts (5.3%) sit on a wrong account (64) or a non-account (3), 66 of them website visits (8.6% of 764 website alerts). Queue: 548 rows a year, about 10.5 a week, 181 of them (33.0%) companies that are not accounts.
- The README matching text carries these numbers and says that the 10% wrong-domain rate is a generator setting, so the precision mostly restates it.
- Tests: 1 more (the feed rows add up to the matching totals and to the alerts).

## 19. Review fix 6: the no-look-ahead test has more blind spots than stated
- Review finding: account owner, segment and name are current-state fields with no history, like the fit fields, and routing uses the current owner. Only the fit fields were named as unprotected.
- Before: README, `DESIGN.md` and the test named field workers and tooling only.
- After: owner, segment and name are listed next to the fit fields in the README, `DESIGN.md`, `routing/lookahead.py` and the docstring of `tests/test_no_lookahead.py`. `VALIDATION.md` section 7 has a generated table: changing each field for every account moves decisions dated on or before 2026-06-30 (5,180 compared): owner 640 (12.4%), segment 6 (0.1%), name 3,348 (64.6%), fit fields 989 (19.1%).
- Tests: 4 more, one per field, that assert earlier decisions do move, so the limit is recorded in code.

## 20. Review fix 7: the chance test
- Review finding: 0.0005 is the floor of 2,000 shuffles and not a measured value. The shuffle draws accounts on the same date and fit band and ignores that 997 alerted account-days sit on 401 accounts. An account-level redo (first alert per account, 401 units) was still at the floor.
- Before: tables and prose printed 0.0005 as a p value for the whole rule, `new_hire` and `job_advert`. The account caveat was in `reports/BACKTEST.md` and `DESIGN.md` only.
- After: every p value at the floor reads "below 0.0005 (the floor of 2,000 shuffles)" (`reports.pfmt`), in the reports, `VALIDATION.md` and the README. `backtest.run_backtest` adds an account-level version (`account_level`) and the chance maximum; `reports/BACKTEST.md` shows it beside the alert-level one. Whole rule: 217 of 401 accounts opened a deal against a chance mean of 169.0 and a chance maximum of 204, again at the floor. `new_hire` 116 of 178 and `job_advert` 50 of 94 stay at the floor. `partner_post` 0.2979 and `company_news` 0.2734 stay at chance.
- What the account-level version also shows, and the README says: `web_visit` gives 0.0465, under 0.05, although it was planted with no tie (the alert-level result is 0.2584). 68 of its 316 accounts also carry a tied alert of another type. Five types are tested, so this may be chance. `VALIDATION.md` section 6 marks it as a false positive at account level.
- The caveat on alerts per account is now in the README and `VALIDATION.md` as well as `reports/BACKTEST.md` and `DESIGN.md`. Earlier entries 9 and 11 are history and keep the old "0.0005".
- Tests: 4 more (the floor is written as a floor; no document has a bare 0.0005; one unit per account; the account-level test has a chance maximum).

## 21. Review fix 8: the base rate
- Review finding: about a third of eligible account-days are followed by a new deal within 60 days, far above what a real programme sees, and the rate falls over the year.
- Before: the base rate was only the "Rate (pooled)" column, over the whole year.
- After: `reports/BACKTEST.md` has "The base rate, first half against second half" (split at 2026-06-01, the split the one-rule demonstration already used). Whole rule, first half: 291 of 529 alerts opened a deal (55.0%) against a matched rate of 43.3% (lift 1.27). Second half: 136 of 468 (29.1%) against 23.4% (lift 1.24). New-business deals by created date: 662 before the split and 211 from it. `VALIDATION.md` section 6 adds the tied share of the alerts by half: 109 of 529 (20.6%), then 32 of 468 (6.8%).
- The README says that the base rate is a property of this data set and does not transfer. It does not say what real programmes see, because nothing in this build measures that.
- Tests: 1 more (the halves partition the alerts in the window).

## 22. Review fix 9: simulated outcomes are marked
- Review finding: `crm_tasks.csv` holds "completed" and "acted" states for 384 tasks and `alerts.csv` has `final_state`, and nothing in the files says that the responses are simulated.
- Before: three files carried a rep response with no marker (`alerts.csv`, `crm_tasks.csv`, `crm_signal_log.csv`). 1,256 alerts, 384 of them with the state `acted`.
- After: each of the three files has a `simulated` column. It is true on all 1,256 alert and task rows and on the 1,256 signal log rows that have an alert, and false on the 8,401 signal log rows that have none. `reports/PIPELINE_REPORT.md` and the README say so.
- Tests: 2 more (every file with a response column has `simulated`, and it is true exactly where a response exists; the column list of each file ends with it).

## 23. Review fix 10: smaller wording
- The one-rule demonstration (`web_visit` points 45 to 25) is circular: it lowers the points of the type with the lowest lift (1.04), so the alerts that are left hit more often whichever way the data fall. `reports/BACKTEST.md` and the README now say so next to it, keep it marked in-sample and not applied, and show the half-year split with rates. Before: kept alerts 284 of 558 (50.9%) with no split of rates. After: kept 63.5% in the first half (191 of 301) and 36.2% in the second (93 of 257); the base rate falls over the same months (entry 21).
- Entry 11 is corrected with a dated note in place, not rewritten. It said validation was done with no changes afterwards, but the two matching fixes of entry 4 were found by reading answer-file counts. The note says so.
- The 100 missed duplicates with event times more than 48 hours apart are by construction. `VALIDATION.md` section 3 and the README now say that the generator gives 20% of second reports an event time 49 to 72 hours from the first, against a 48-hour window.
- Tests: 2 more (the duplicate misses text; the entry 11 note exists).

## 24. Review fix 11: what a real signal programme has that this does not
- Before: the README listed what was cut, but not the parts of a real programme that change what a backtest can mean (a holdout, contact-level resolution, noisy visitor identification, a feedback loop, a first-touch target, vendor cost and coverage, ownership history).
- After: a README section "What a real signal programme has that this does not", seven plain items. The first says why alert-to-deal is circular in real data and why only a holdout separates the alert from the account's own intent.
- Tests: 1 more (the section is present, with its seven items).

## 25. README: "What breaks, and how it was found" tells the review
- Before: the section listed what broke during the build and did not mention the review or its findings.
- After: one bullet with the review's verdict (a careful plumbing and testing exercise with a vacuous effect test) and eight sub-bullets, one per finding, each with numbers from the generated reports. It says that none of the findings was answered by changing a rule.
- Tests: 1 more (the section names each finding).

## 26. Review fix 12, part 1: two experiments, hypotheses written before any run
- Scope: S1 to S11 of the review (entries 14 to 25) are done and the full suite passes (173 tests). Only then are two single-rule experiments added. Each is run alone against the unchanged baseline, in-sample, with nothing applied to `config.yaml`. This entry is committed before either experiment was run. The hypotheses and the ranges that make each one hold are in `routing/experiments.py` (`EXPERIMENTS`) and repeated here.
- Mechanism: two switches that are empty in `config.yaml`: `scoring.solo_blocked_types` (a listed type may not alert unless another type is on the account within the stacking window; reason code `solo_not_allowed`) and `suppression.breakthrough_types` (a listed type skips the recently-alerted rule). With both empty the baseline is byte-identical to before.
- Experiment a, "a website visit cannot alert on its own" (`solo_blocked_types: [web_visit]`). Hypothesis: most website alerts are alone on their account, so alerts fall by 35% to 65%; wrong-account alerts fall by 40 or more (67 at baseline); planted signals that reach an alert rise by 5 to 56 (154 at baseline), because fewer website alerts block them; alerts per rep per day fall to 0.15 to 0.30 (0.430 at baseline); the hit rate of the kept alerts rises, which is circular. To watch: a real buyer's first sign may be a visit, and this data cannot show that.
- Experiment b, "a new hire or a job advert may break through the 14-day window" (`breakthrough_types: [new_hire, job_advert]`). Hypothesis: alerts rise by 100 to 300; planted signals that reach an alert rise by 10 to 40; alerts per rep per day rise to 0.47 to 0.56; the digest grows from 10 to between 15 and 60 items; repeat alerts (an alert within 14 days of an earlier one on the same account) go from 0 to between 80 and 300; the added alerts hit at 25% to 45%; wrong-account alerts change by fewer than 10. To watch: repeat alerts are what the window was built to stop.
- Tests: 7 more in `tests/test_experiments.py` (both switches off in the file; a lone website visit is blocked when on and a stacked one is not; only the listed type is blocked; a listed type gets through the window and an unlisted one does not; repeat-alert count; each hypothesis has ordered ranges).

## 27. Review fix 12, part 2: the experiments, run
- Added `reports/EXPERIMENTS.md`, written by the validation step (`validation.experiments_md`) because it counts planted signals, and wired into `run.py`. Hypotheses are as committed in entry 26. Nothing in `config.yaml` changed.
- Experiment a, a website visit cannot alert on its own: alerts 1,256 to 907 (minus 27.8%), alerts per rep per day 0.430 to 0.311, wrong-account alerts 67 to 33, planted signals that reach an alert 154 to 174, alerts that opened a deal 427 to 341, one alert on a planted signal lost. 2 of 5 checks held. Missed: the fall in alerts (27.8%, hypothesised 35% to 65%), the fall in wrong-account alerts (34, hypothesised 40 or more), alerts per rep per day (0.311, hypothesised 0.15 to 0.30).
- Experiment b, a new hire or a job advert may break through the window: alerts 1,256 to 1,442, 0.430 to 0.494 per rep per day, digest items 10 to 18, repeat alerts 0 to 206, planted signals that reach an alert 154 to 222, wrong-account alerts unchanged at 67. 5 of 7 checks held. Missed: planted signals reached (plus 68, hypothesised 10 to 40) and the hit rate of the added alerts (62.7%, hypothesised 25% to 45%, because 68 of the 201 added alerts are planted signals).
- README: a section with these results, and pointers from "What was cut" and "Open decisions".
- Tests: 2 more in `tests/test_experiments.py` (the experiment numbers are consistent and each verdict follows its range; the committed page exists and says not applied).


## 28. Small fixes from a reader's scratch runs, 1: the threshold sentence follows the numbers
- Found by running the build on a scratch copy with the website-visit points at 25. `reports/BACKTEST.md` still said that the data shows no gain from the scoring threshold, under a table with a difference of plus 11.8 points and a shuffle result at the floor.
- Before: the sentence was fixed text.
- After: `reports.threshold_verdict` picks the sentence from the numbers. A gain if the alerted rate is higher and the shuffle result in that direction is under 0.05, a loss if it is lower and the shuffle result in that direction is under 0.05, otherwise no measurable gain. The rule is printed after the sentence. On the shared data the sentence now reads "no measurable gain" (difference minus 0.7 points, shuffle results 0.6277 and 0.4208), the same verdict as before. No rule, window, cap or generator setting changed.
- Tests: 5 more in `tests/test_small_fixes.py` (each of the three cases, the rule and its edge at exactly 0.05, and the shared data).

## 29. Small fixes from a reader's scratch runs, 2: the scoring threshold can be 0
- Found by setting `scoring.alert_threshold` to 0 on a scratch copy. `run.py` stopped with a ZeroDivisionError in `alerted_vs_cleared`, because no account-day scores below 0 and the "cleared, not alerted" group is empty. The README recommends cutting the threshold, so the build has to run without one.
- Before: the label shuffle divided by the size of each group.
- After: if either group is empty, no difference and no shuffle are computed (the values are `None`), and `reports/BACKTEST.md` says that the group is empty. The one-rule demonstration had the same gap (nothing removed gives "nan points" and a shuffle result at the floor); it now prints n/a and says which group is empty. With the shared data the reports are byte-identical to before. With the threshold at 0 the run completes: every signal that clears suppression alerts, and the three reports and the validation page are written. No rule, window, cap or generator setting changed.
- Tests: 2 more in `tests/test_small_fixes.py` (the empty group by hand; the pipeline and the three text reports at threshold 0 on the full data).

## 30. Small fixes from a reader's scratch runs, 3: the noise type was set before the backtest
- Before: the README bullet under "What breaks" said the backtest "later showed" the opposite order of value for `web_visit`. That reads as a discovery. The design page (section on the planted relationship) and `generator_config.yaml` (`tied_fraction` 0) set `web_visit` as noise before any code existed.
- After: the bullet says that the design page and the generator config had already set `web_visit` as noise, that the build recovered what was planted and did not discover it, and keeps the point that stands: the scoring rules rank the noise type highest. The wording was searched for in every markdown file and in the report code. It was in this one place.
- Tests: 1 more in `tests/test_small_fixes.py`.

## 31. Small fixes from a reader's scratch runs, 4: "tied" is defined on each base it is counted on
- Before: "tied" was used on five counts (476, 465, 421, 154, 141) and one README sentence set tied first reports of one type beside all tied rows.
- After: `VALIDATION.md` section 6 has a generated table, "What 'tied' counts", with one line per base: all tied rows written by the generator (476), tied rows that passed intake (465), tied first reports that passed intake (421), tied rows that became an alert (154), tied first reports that became an alert on the right account (152, the Alerted column of the funnel, which differs from 154 because it counts first reports on the true account only), and tied alerts with a full 60-day outcome window (141). That is six bases, one more than the reader listed. The README sentences, the validation page and the experiments table now name the base they use.
- Tests: 2 more in `tests/test_small_fixes.py` (the counts nest and come from the answer file; the table and the README pointer exist).

## 32. Small fixes from a reader's scratch runs, 5: the experiments page says what its hypotheses were
- Before: experiment a said that alerts per rep per day fall to "about a third of the baseline". A third of 0.430 is 0.143, outside the checked range of 0.15 to 0.30. One of the two checks that held (the hit rate of the kept alerts is above the baseline) is circular, and the page did not say so next to the check. Nothing said that the ranges were written after the baseline numbers were known.
- After: the line now reads "between 0.15 and 0.30, against 0.430 at baseline", and the page records that the wording was corrected after the run and that the ranges were not changed. The circular check is marked in its own row, and the count line says that 1 of the 2 checks that held is circular. Both experiments carry a line next to the hypotheses: the ranges were written with the baseline numbers in view, so they were not blind, and the hypotheses and the results were committed minutes apart (entries 26 and 27). The README says the same. The results and the verdicts did not change.
- Tests: 1 more in `tests/test_small_fixes.py`.

## 33. Small fixes from a reader's scratch runs, 6: run times as ranges
- Before: the README said that `run.py` takes "about 40 seconds" and the tests "about two minutes".
- After: `run.py` took 38 to 58 seconds and the test suite 100 to 150 seconds on a shared machine, and the README gives those ranges.
- Tests: 1 more in `tests/test_small_fixes.py`. `tests/test_readme.py` lists 58, 100 and 150 with 38 as run times, which no generated file holds.

## 34. Small fixes from a reader's scratch runs, 7: who the reviewer was
- Before: the README called the review "independent" and never said who the reviewer was.
- After: the README describes the reviewer in the words of the root README: a separate reviewer that had not seen the build being made. Nothing more is claimed about the reviewer.
- Tests: 1 more in `tests/test_small_fixes.py`.

## 35. A digest alert whose delivery falls after the end of the data (found when the branches were merged, fixed on the integration branch)
- Before: with `alert_threshold` 0 and `recently_alerted_days` 7 together, `run_pipeline` stopped with an `IndexError` at `routing/pipeline.py` line 82. A digest alert created on the last day of the data (2026-11-30) is delivered the next weekday, after the data ends. Its simulated history is cut at the end of the data, so it was empty, and the code read `history[-1]`.
- After: such an alert has an empty history and the final state `not_delivered_in_window` (not delivered within the window). Its task status is `open`. The state table in `reports/PIPELINE_REPORT.md` shows the new row only when at least one alert is in it, so the default reports are unchanged. With the two settings above, the full pipeline runs on the generated data: 2,145 alerts, 1 of them not delivered in the window.
- Default reports: byte-identical (a full `run.py` left no text or chart file changed).
- Run times, measured on one machine with Python 3.13: the test suite took 203 seconds (197 tests) and `run.py` 50 seconds. The README range for the suite is now 100 to 205 seconds.
- Tests: 1 more in `tests/test_pipeline.py`. It fails with the same `IndexError` without the fix.

## 36. README restructured for a first-time reader (2026-12-06)
- What moved: the README now opens with what the build does for a revenue team, then the workflow diagram, then a short "Limits" block (a one-line summary of the limits sits above the diagram, so it is within the first 30 lines; the three caveats that opened the page, each in one or two lines, plus a link for the answer file), then five findings. The full list of 11 findings moved unchanged to `FINDINGS.md`, which also explains lift, shuffle test, tied alert and backtest in a few words. Long bullets in "How the evidence is built" and "Validation against the answer file" were split into sub-bullets with no text dropped.
- What was reworded: the opening paragraph and the five findings are new plain-language summaries. A sentence on what "tied" means and that every sentence below names its base was added above the tied-alert split. The reference to the first findings bullet now points to `FINDINGS.md`. The closing line "Built with an AI coding assistant..." was removed, because it now appears once in the top-level README.
- Doc test changed: `tests/test_readme.py`, `test_the_readme_has_its_sections_and_the_limits_on_the_first_screen`. It no longer requires the closing line or "synthetic" in the first 2,500 characters. It now requires the one-line limits summary (synthetic data, no real rep, nothing connected) within the first 30 lines and the full "Limits" block, the section order (what it does, diagram, limits, findings, what breaks), "The one step to cut", and the link to `FINDINGS.md`. The number check still covers every number in the README.
- No number, result, rule, config value or generated file changed.

## Company rename
Renamed the invented company; the earlier name turned out to belong to a real business.

## 37. The tests no longer rewrite the tracked charts (6 December 2026)
- Found by a clean-clone run: running the test suite rewrote four tracked PNG files in `reports/charts/` (`backtest_by_type`, `cap_sensitivity`, `rep_day_distribution`, `volume_by_stage`). The cause was `test_run_py_regenerates_every_text_file_identically`, which ran `run.py` in the build folder.
- Changed the test only. It now copies the build folder and the shared `data/` folder into a temporary folder, runs `run.py` there, and compares every text and CSV file with the tracked copy. It also checks that the four charts were written. `run.py` and the chart code are unchanged.
- Tests: 198 passed (corrected from 197 on 2026-12-06; `--collect-only` counts 198). `git status` is clean after the suite.

## 38. README accuracy pass after the restructure (2026-12-06)
- Reworded: the opener no longer says "clearer" alerts or that the build updates the CRM as if live. It says the alerts and CRM update are written to files that stand in for the CRM, and carries no figures. Results moved into "What it found". "Suppression does the work" became "Suppression removes most of the volume" (README and `FINDINGS.md`). The threshold finding now says the data was built so only signal type matters, so it could not show a gain from fit, freshness or stacking, and that cutting it is for the owner to confirm. The "where signals go" bullet now includes "scored below the threshold" (845). The website-visit bullet gives the lift (1.04), what chance gives (0.2584), the account-level 0.0465 and "displaced some useful signals" (89 of 465 tied rows suppressed as recently alerted, 56 of those 89 behind an untied visit). Rep load is stated as 0.430 alerts a day against an assumed 2.899.
- Restored in Limits: the generator read real deal creation dates and placed tied signals 3 to 40 days before them, so the backtest can only recover what was planted; and the answer-file bullet (cannot be proven from the git history).
- Moved: "Limits" (5 bullets) now sits above the diagram. The "Limits in short" line is gone. The last Limits bullet links the glossary.
- Fixed: two entries were numbered 36; the later one is now 37, and its test count is corrected from 197 to 198 (the real count from `--collect-only`). The count in entry 35 is a count from the earlier date and is unchanged.
- Doc test changed: `tests/test_readme.py`, `test_the_readme_has_its_sections_and_the_limits_on_the_first_screen`. It now pins the page pattern: no "Limits in short" line anywhere, "## Limits" with 3 to 5 bullets inside the first 30 lines and above the diagram, the answer-file and 3-to-40-days wording in the first 30 lines, the glossary link as the last bullet, an opener with no figures, and at most 6 findings.
- No number, rule, config value or generated file changed.

## 39. One wording change in "What breaks" (2026-12-06)
- Reworded: "The noise type blocked the useful signals" is now "The noise type displaced some useful signals." The evidence is 56 of 89 suppressed tied rows sitting behind an untied website visit. That supports "displaced some", not "blocked".
- Doc test changed: `tests/test_review_fixes.py`, `test_what_breaks_tells_the_review_and_does_not_soften_it`, now pins "displaced some useful signals" instead of the old phrase.
- No number, rule, config value or generated file changed.

## 40. Final accuracy pass (6 December 2026)
- Reworded: "real deals" is now "the deals in the shared synthetic data" in `README.md` (Limits and the tied-alert bullet), `FINDINGS.md`, and the generated `VALIDATION.md` and `reports/BACKTEST.md` (changed in `routing/validation.py` and `routing/reports.py`), because the data is synthetic and the old wording could be read as real-world deals.
- Reworded in the generator (`routing/reports.py`) and regenerated with `python workflows/buying-signal-routing/run.py`: "Suppression does the work" is now "Suppression removes most of the volume" in `reports/VOLUME.md`. Only those wording lines changed in the generated files; no number changed.
- No test pinned the old phrases, so no test changed.
