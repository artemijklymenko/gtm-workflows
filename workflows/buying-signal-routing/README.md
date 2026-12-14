# Buying-signal routing

## What this does for a revenue team

Sales reps get more buying signals than they can read: a new hire at a target account, a job advert, a website visit. This build decides which signals deserve a person's attention. For each one it writes an alert to the account owner, or a reason for dropping it, and it writes a CRM update. Alerts and CRM updates are written to files that stand in for the CRM, and RevOps can see why every signal was kept or dropped.

The filtering rules are called suppression: the account is already a customer, already has an open deal, is on a do-not-contact list, or was alerted recently. A scoring step then decides which of the rest alert. The company is Nethbrook, a fictional B2B SaaS business (see `../../company/`).

## Limits

- **Synthetic data on an invented company.** The generator read the creation dates of the deals in the shared synthetic data and placed signals tied to them 3 to 40 days before, so the backtest can only recover what was planted. Nothing here is blind or independent, and nothing says that an alert causes a deal.
- **No real rep saw an alert.** Rep responses are simulated and marked `simulated` in every output file that carries one. They support no conclusion about rep behaviour.
- **Nothing is connected.** No CRM, chat tool, email or AI model is called. The alert text is a template and the CRM output is a set of CSV files.
- The first analysis was written without consulting the answer file, but that cannot be proven from the git history, because the file was in the repository throughout. See [VALIDATION.md](notes/VALIDATION.md).
- Terms are explained in the [glossary](../../docs/GLOSSARY.md).

## The workflow on one page

```mermaid
flowchart LR
    A["Signal in: six feeds, one row per event"] --> B["Intake: check every row"]
    B -->|"bad row"| R["Reject file with a reason"]
    B --> C["Match the company to an account"]
    C -->|"not sure"| Q["Queue: needs a person"]
    C -->|"no account"| U["Unmatched file"]
    C --> D["Drop duplicates across feeds"]
    D --> E["Suppress: do-not-contact, customer, open deal, too old, alerted recently"]
    E --> F["Score: type, freshness, account fit, stacking"]
    F --> G{"Score at or above the threshold?"}
    G -->|"no"| L["Signal log only"]
    G -->|"yes"| H["Route: account owner, or cover if away"]
    H --> I{"Rep under the daily cap?"}
    I -->|"yes"| J["Message out: one alert from a template"]
    I -->|"no"| K["Message out: next-day digest"]
    J --> M["Response handled: acknowledged, acted, dismissed with a reason, expired"]
    K --> M
    M --> N["CRM updated: task, account note, signal log"]
    L --> N
```

## What it found

- **Most signals never reach a rep.** The year's signals become 1,256 alerts. The rest are rejected at intake, set aside for a person, removed as duplicates, suppressed, or scored below the threshold (845 of them). In this simulation each rep gets 0.430 alerts a day against an assumed 2.899 items a day (the 2.899 is an assumption about the old process, not a measurement).
- **Suppression removes most of the volume.** It accounts for 74.5% of the reduction from matched items to alerts, mostly because the account already has an open deal or is a customer.
- **On this synthetic data the scoring threshold adds nothing measurable.** Account-days scored below it opened a new deal 43.6% of the time, the alerted ones 42.8%. The data was built so that only signal type matters, so it could not show a gain from fit, freshness or stacking. It is the step the build recommends cutting, for the owner to confirm (see "The one step to cut" below).
- **Website visits are scored highest and look like noise.** They make up 60% of the alerts. Their lift is 1.04, and chance gives that or more in 0.2584 of the shuffles. At account level the test gives 0.0465, which may be chance. They displaced some useful signals in this data: 89 of the 465 tied rows that passed intake were suppressed as recently alerted, and 56 of those 89 sat behind an untied website visit.
- **The backtest recovers what was planted and little else.** The alert rule looks better than comparable accounts only because the generator planted that link. Without the planted alerts the gain is gone.

The full list, with every count and its base, is in [FINDINGS.md](notes/FINDINGS.md). The report files are in `reports/`: [VOLUME.md](reports/VOLUME.md) and [BACKTEST.md](reports/BACKTEST.md).

The design is in [DESIGN.md](DESIGN.md), written before the code. Changes after that are dated amendments. The change log is [CHANGELOG.md](notes/CHANGELOG.md). The comparison with the answer file is [VALIDATION.md](notes/VALIDATION.md).

## Stages and reason codes

Every rule and threshold is in `config.yaml`. Every signal ends in one place with one reason code.

| Stage | Reason codes |
|---|---|
| Intake | `unknown_feed`, `missing_type`, `unknown_type`, `feed_type_mismatch`, `bad_timestamp`, `arrival_before_event`, `no_company_identifier`, `duplicate_signal_id` |
| Matching | matched, `ambiguous` (queue, with candidates), `no_account` |
| Dedupe | `duplicate_cross_source`, `duplicate_same_feed` |
| Suppression | `do_not_contact`, `existing_customer`, `open_deal`, `too_old`, `recently_alerted` |
| Scoring | `below_threshold`, and `solo_not_allowed` (only when an experiment switch is on) |
| Routing | `owner_on_leave`, `owner_left`, `no_owner`, `cap_overflow`, `unrouted` |
| Outcome | `sent`, `digested`, `acknowledged`, `acted`, `dismissed` (with a reason), `expired` |

The CRM-shaped files in `out/` are `crm_signal_log.csv` (every signal), `crm_tasks.csv`, `crm_notes.csv` (the alert text, on the account), `alerts.csv`, `rejects.csv`, `needs_person_queue.csv`, `unmatched.csv` and `unrouted.csv`.

## How the evidence is built

- **No look-ahead.** The pipeline runs in arrival order and every lookup takes a date. A mutation test changes everything dated after a cut-off (deals, closes, customers, accounts, flags, leave, later signals) at three cut-offs and compares every earlier decision and alert text: 0 of 2,287, 5,180 and 7,370 moved. Three leaky variants must fail the same test, and each does.
  - The test cannot protect the account owner, segment and name, or the fit fields (field workers and tooling). They are current-state fields with no history, and routing uses the current owner. Changing each for every account moved 640 (owner), 6 (segment), 3,348 (name) and 989 (fit fields) of 5,180 decisions dated before 2026-06-30. A leak through those fields would pass.
- **The answer file is never read.** `answer/signals_truth.csv` and `generator_config.yaml` hold what was planted. A test fails on any file open of either path while the pipeline runs, a second test runs everything with no answer folder near the inputs and compares every output by hash, and a third fails if any module except the generator and the validation step names them.
- **Backtest.** For each alert and each type: of the accounts alerted, the share that opened a new-business deal in the next 60 days, against comparable accounts on the same date and fit band that were not alerted (exact counts in `reports/BACKTEST.md`).
  - A shuffle test picks the same number of accounts at random from the same date and band 2,000 times and counts how often chance alone gives as many deals. The whole-rule lift and the lift by type are not findings: see the bullet "The backtest recovers what was planted, and shows little else" in [FINDINGS.md](notes/FINDINGS.md).
  - The shuffle counts every alerted account-day as an independent draw, but the 997 alerts sit on 401 accounts. A version with one unit per account (its first alert) is in `reports/BACKTEST.md` and `notes/VALIDATION.md`. A shuffle result at the smallest value the test can give is written as p below 0.0005 (the floor of 2,000 shuffles). It is not zero.
- **Volume.** `reports/VOLUME.md`: alerts per rep per day at each stage, what each stage removed and why, and the cap at five values.

![Items per rep per day by stage](reports/charts/volume_by_stage.png)

![Alerted accounts against comparable accounts](reports/charts/backtest_by_type.png)

## Validation against the answer file

Full counts in [VALIDATION.md](notes/VALIDATION.md).

- Intake: 204 of 204 planted defects rejected with the planted reason.
- Matching: 8,466 auto-matched, 8,170 right and 290 wrong (96.5% precision).
  - The wrong ones are website rows with a wrong domain and no company name, which the rule cannot see. 6 companies that are not accounts were matched to an account.
  - By feed the precision is 91.4% on the website feed and 99.8% or better on each of the others.
  - At alert level, 67 of 1,256 alerts (5.3%) sit on a wrong account or on a company that is not an account, and 66 of those are website visits (8.6% of the 764 website alerts).
  - The 10% wrong-domain rate is a generator setting, so the precision mostly restates it and says little about real feeds. The ambiguous queue is 548 rows a year, about 10.5 a week, and 33.0% of it is companies that are not accounts.
- Duplicates: 457 second reports found and 155 missed (100 with event times more than 48 hours apart, 55 whose first report never reached dedupe). The 100 are by construction: the generator gives 20% of second reports an event time 49 to 72 hours from the first, against a 48-hour window. All 20 bursts left one signal.
- Suppression: no error in either direction when the match was right. All errors follow a wrong match. The check shares its definitions with the pipeline, so it finds implementation errors and not wrong definitions.
- Ranking of the types: `new_hire` and `job_advert` found. `partner_post` not separable from chance. `company_news` and `web_visit` at chance.
- Tied alerts are alerts on a signal that the generator placed before a deal in the shared synthetic data. "Tied" is counted on six bases, each defined in the table "What 'tied' counts" in `notes/VALIDATION.md` section 6, and every sentence below names its base.
- Alerts split into tied and not tied (section 6, base: the 997 alerts with a full outcome window): 141 tied alerts, 141 hits by construction. 856 not tied alerts, lift 1.03.

## What breaks, and how it was found

- Matching queued 400 companies that are not accounts as "low confidence", because candidates were kept by a cheap upper bound and not by the real score. Found by reading queue contents against the answer file. Fixed (queue 625, then 548 after the next item).
- Matching queued 73 signals with an exact account name, because a sibling account scored within the gap. Found the same way. An exact normalised name now wins over a near sibling.
- The first monitor rule fired 20 to 38 times a year on quiet feeds (a median of one or two signals a day). Found by running it on this data. It now needs a rise of 3 square roots of the median, and a quiet feed needs enough silent days that 8 events were expected.
- A planned leaky variant for the mutation test (an open-deal rule that ignores created dates) did not fail it, because the mutated future gave the same answer under that leak. It was replaced by a leak the mutation can reach (the do-not-contact date ignored). The lesson is that the mutation only catches leaks in what it changes. Account owner, segment, name and the fit fields (field workers, tooling) have no history in the shared data and cannot be mutated by date, so a leak there would pass. `notes/VALIDATION.md` section 7 shows that changing them moves earlier decisions.
- The first validation counted 163 distinct events merged by dedupe. Most follow a wrong account match. The table now separates them from merges on the true account.
- The design set `web_visit` highest and `job_advert` fourth. The design page and `generator_config.yaml` had already set `web_visit` as noise, with no tie to deals, before any code was written. The build recovered what was planted and did not discover it. What stands is that the scoring rules rank the noise type highest. Nothing was tuned afterwards (see "Open decisions").
- A separate reviewer that had not seen the build being made reviewed the finished build. It found the pipeline clean and reproducible, no look-ahead in anything that carries a date, and the answer file kept apart. It judged the build a careful plumbing and testing exercise with a vacuous effect test. Each finding below is now in the reports as a generated table, and none was answered by changing a rule. No type points, threshold, window or cap were changed.
  - The backtest measured the generator. 141 of the 997 alerts with a full window sit on a tied signal and all 141 hit by construction. The other 856 hit at a lift of 1.03. The whole-rule lift of 1.26 restates the planted share. Found by splitting alerts with the answer file.
  - The scoring threshold did not discriminate. Alerted account-days opened a deal 427 of 997 times (42.8%), and account-days that cleared suppression but scored below the threshold 291 of 668 times (43.6%).
  - The noise type displaced some useful signals. 89 of the 465 tied rows that passed intake were suppressed as recently alerted, 56 of them behind an untied `web_visit` alert.
  - The volume headline was partly a planted burst and the cap itself. The 29 includes a burst of 20, the 3 is the cap value, and the maximum before the cap is 5. 29.7% of alerts arrive on a weekend.
  - Matching was worse on the website feed (91.4%) than the overall 96.5% showed, and 67 of 1,256 alerts (5.3%) sit on a wrong account or a non-account.
  - The no-look-ahead test had more blind spots than stated: owner, segment and name as well as the fit fields.
  - The chance test was at its floor of 2,000 shuffles and counted alerts on one account as independent. At account level `web_visit` gave 0.0465 although it was planted with no tie.
  - The base rate (about a third of comparable account-days) is a property of the data set, and the simulated rep responses had no marker in the output files.

## The one step to cut, as a recommendation

This is a recommendation for the owner to decide. Nothing was changed.

The design page first named the stacking bonus, for upkeep cost and not for evidence. The evidence now points at the scoring threshold. It removes 845 signals that open deals as often as the ones it keeps (43.6% against 42.8%). Without it, the volume after suppression is 2,101 items, 0.720 per rep-day, and 1.1% of rep-days are above 3. That is a ceiling, because more alerts would make more later signals count as recently alerted. The stacking bonus is part of the same scoring step and goes with it.

The cap is not the step to cut. It binds on 9 rep-days and costs almost nothing. Suppression is not it either: it removes most of the volume and the reason codes are plain. One limit applies to this advice. The generator ties planted signals to deals by type only, so the data cannot show a gain from fit, freshness or stacking in either direction. What it does show is that the type points put the noise type first.

## Two single-rule experiments (in-sample, not applied)

`reports/EXPERIMENTS.md` changes one rule at a time against the unchanged baseline. The hypotheses and their ranges were committed before either run, but the ranges were written with the baseline numbers in view, so they were not blind, and the hypotheses and results were committed minutes apart. Both changes are in-sample on synthetic data, are not applied to `config.yaml`, and are for the owner to decide.

- **A website visit cannot alert on its own.** Alerts fall from 1,256 to 907 (27.8%, less than the 35% to 65% hypothesised), and alerts per rep per day from 0.430 to 0.311. Wrong-account alerts fall from 67 to 33. Tied rows that passed intake and reach an alert (of 465) rise from 154 to 174. What got worse: 1 alert on a planted signal is gone, and the number of alerts in the window that opened a deal falls from 427 to 341. 2 of 5 checks held, and 1 of those 2 is circular (removing the noise type raises the hit rate of what is kept).
- **A new hire or a job advert may break through the 14-day window.** Alerts rise to 1,442, alerts per rep per day to 0.494, digest items from 10 to 18, and repeat alerts (within 14 days of an earlier alert on the account) from 0 to 206. Tied rows that passed intake and reach an alert (of 465) rise from 154 to 222, more than the 10 to 40 hypothesised. The added alerts hit at 62.7%, and 68 of the 201 added alerts are planted signals. Wrong-account alerts stay at 67. 5 of 7 checks held.

## What was cut

- A real CRM, chat tool or email, and any AI model. The CRM is CSV files and the alert text is a template.
- Working hours, time zones and weekend handling. A day is a calendar day, and signals arrive on every day of the week. 29.7% of alerts arrive on a weekend and go out at once. Weekend handling is not designed.
- Ranking alerts inside a day. The cap takes alerts in arrival order, so an early weak alert can use a slot that a later strong one would need.
- Letting a stronger new signal through the 14-day "recently alerted" window. Tried as experiment b in `reports/EXPERIMENTS.md` and not applied.
- A person's workflow for the ambiguous queue, and creating accounts from companies that are not accounts.
- Learning weights from outcomes. The type points are design-time assumptions.
- Account field history. The shared data has none for the owner, segment, name, field workers or tooling, so the pipeline uses today's value as if it were known from the created date. Fit uses field workers and tooling that way, and routing uses the current owner.
- A time-split evaluation of the whole rule. Only the one-rule demonstration is split by half-year.
- A monitor job. The checks exist as functions with tests on made-up series.
- Any conclusion from the simulated rep responses.

## What a real signal programme has that this does not

- **A holdout or a randomised control.** In real data a deal is created by a rep after outreach. An alert prompts the outreach, and the outreach creates the deal, so alert-to-deal is circular. Only a holdout can separate the two: a random share of signals that would have alerted is withheld, and the deal rates of the two groups are compared. Nothing here is withheld, and the link was planted.
- **Contact-level resolution.** An alert goes to an account owner. It does not name a person in the buying group, so it cannot say who to write to.
- **Noisy website visitor identification.** Here a visit carries a domain that is mostly exact. In practice the identification is noisy, full of bots and limited by consent rules. The 10% wrong-domain rate is a generator setting and says little about real feeds.
- **A closed loop from rep dispositions into the weights.** Dismissals and acted alerts do not change any type points or threshold. The responses here are simulated, and the points are design-time assumptions.
- **A time-to-first-touch target.** Nobody measures how long an alert waits for a first touch, and nothing sets a target for it.
- **Vendor cost and coverage.** The feeds are invented. Nothing says what a real feed costs, which share of accounts it covers, or how late it is.
- **Ownership history.** The account owner is today's value. A real programme needs to know who owned the account when the signal arrived.

## Decisions a team would need to make

None of these is confirmed. The current values are in `config.yaml`.

1. Alerts per rep per day: 3 (an assumption; the data cannot say).
2. Overflow rule: next-weekday digest, in arrival order. The alternative is a daily batch ranked by score.
3. Alert threshold 50 and type points 40, 30, 25, 20 and 45 for `new_hire`, `job_advert`, `partner_post`, `company_news` and `web_visit`. Whether website visits should alert on their own, given their score and lift above (experiment a in `reports/EXPERIMENTS.md`), and whether a new hire or a job advert may break through the recently-alerted window (experiment b).
4. Outcome window 60 days, and new-business deals only (expansion deals excluded).
5. Too-old limit 14 days, dedupe window 48 hours, recently-alerted window 14 days.
6. Matching thresholds 0.90, 0.75 and 0.08, and who works the ambiguous queue (RevOps assumed).
7. Fallback when the owner is away: covering AE with the fewest alerts that day, then the manager.
8. Digest delivery at 08:00 on the next weekday, and response expiry after 72 hours.
9. The source of the do-not-contact list and the leave calendar. Both are invented inputs here.
10. Weekend handling: whether an alert that arrives on a Saturday or Sunday goes out at once (now), waits for Monday or goes into a digest, and whether the volume baseline counts weekdays only.

## How it is tested

- The full suite: `python -m pytest workflows/buying-signal-routing -q` (100 to 205 seconds on a shared machine).
- Hand-made fixtures with answers worked out by hand: reject reasons, matching cases, dedupe window edges, each suppression edge, score arithmetic, stacking, routing and cap, digest dates, backtest counts, monitor rules.
- Generator: deterministic, leaves the shared tables byte-identical, plants what it says, and the signal file has no answer columns.
- No look-ahead: the mutation test and three leaky variants that must fail.
- Answer file never read: three tests (see above).
- Review fixes (`tests/test_review_fixes.py`, `tests/test_experiments.py`): tied alerts hit by construction and the split adds up, the two groups of the threshold comparison cover every cleared account-day, the volume extras add up, matching by feed adds up, the floor is never written as a bare number, the account-level test has one unit per account, simulated rows are marked, the earlier decisions move when owner, segment, name or fit fields change, and the two experiment switches do one thing each and are off in the config.
- README and design numbers: every number of two digits or more must appear as the same whole number in a generated file (the change log does not count).
- Reports: headline numbers pinned, no em dash or first person in any markdown file, every chart referenced, and `run.py` regenerates every text file with identical bytes.

## Run it

```
pip install -r workflows/buying-signal-routing/requirements.txt
python workflows/buying-signal-routing/run.py                 # 38 to 58 seconds on a shared machine; rewrites out/, reports/ and notes/VALIDATION.md
python -m pytest workflows/buying-signal-routing -q
python -m pytest data/tests -q                       # the shared data is untouched
```

Python 3.12 or later; standard library, PyYAML, matplotlib and pytest only. No network calls. PNG bytes can differ between matplotlib versions, and the text files do not.
