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
