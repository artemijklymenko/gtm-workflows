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
