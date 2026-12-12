# A daily CRM data check that fixes what is safe and routes the rest to its owner

## What this does for a revenue team

Reports, forecasts and automations all read the CRM, and CRM data decays every day. A clean-up project fixes it once and it rots again. This build is the standing control. It scans every day against a catalogue of 27 rules, fixes the safe defects itself, writes merge plans for duplicates that an admin must approve, and sends each owner a ranked digest. Every rule names the build in this repo that breaks when it is violated. Sales owners get a short list of what to fix. RevOps gets a merge queue and a score over time. Finance and leadership get a number they can track.

## The workflow on one page

```mermaid
flowchart TD
    A["CRM export on day 0"] --> B["New records and edits arrive each day"]
    B --> C["Scan against the rule catalogue"]
    C --> D["Safe fixes, logged with before and after"]
    D --> E["Rescan, with duplicate scoring"]
    E --> F["Findings ledger: one finding, one age"]
    E --> G["Merge plans for likely pairs"]
    G --> H["Approval file, admin only"]
    H -->|"approved only"| I["Merge applied, then checked"]
    F --> J["Digest per owner, ranked and capped"]
    J --> K["Owners fix records"]
    K --> B
    F --> L["Quality score and reports"]
```

## See it run

Two accounts for one clinic group arrive in the export. The second was typed with a legal suffix by another rep, and the first carries a do-not-contact flag (last column).

```
A0521,Birchfield Clinics,birchfield-clinics.example,Hamburg,Germany,Diagnostic Labs,,HC_MM,436,R11,prospect,2026-03-20,2026-06-20,true
A0608,Birchfield Clinics GmbH,birchfield-clinics.example,Hamburg,Germany,Diagnostic Labs,+49 246 680 282,HC_MM,436,R11,prospect,2026-08-16,2026-07-20,false
D00961,A0608,R11,Qualified,open,55000,2027-01-26,Book technical call with dispatch lead,2026-08-16,2026-07-20
```

On day 1 the scan scores the pair from five signals (name, domain, city, country, phone) and opens one finding. The RevOps Lead sees it in a grouped digest line:

```
dup_scores:  account,A0521,A0608,0.9,likely,1.0,1.0,1.0,1.0,0.0,,,
digest R17:  1. [high] ACC-DUP-LIKELY: 13 records, for example A0189|A0604, A0206|A0615, A0067|A0620, A0293|A0616, A0521|A0608
```

A plan is written. The survivor is A0608 because it holds the open deal. The opt-out from A0521 survives, and the plan records that the shorter name would be lost. Nothing merges yet.

```
MP-9167d5cc,account,A0521,A0608,0.9,A0608,A0521,has the open deal,2026-10-17,applied,do-not-contact survives,2,1,0,
```

Three days later the scripted admin approves it. The merge runs, then the check runs: two contacts and one deal moved, no opt-out lost.

```
MP-9167d5cc,account,A0521,A0608,confirmed,2026-10-20,admin (scripted)
2026-10-20,MP-9167d5cc,account,A0608,A0521,2,1,0,true,true,passed
```

The finding closes with the reason `merge`:

```
F5dde24ab72,ACC-DUP-LIKELY,account,A0521|A0608,accounts_pair,A0521|A0608,high,R17,2026-10-17,2026-10-17,2026-10-19,1,closed,2026-10-20,merge,
```

## Results on the test data

The data is synthetic and the company is invented. The imperfect results come first, because they are the ones that carry information.

- Account duplicates are only half found at the line where a merge is proposed. At the likely line 21 pairs are flagged and all 21 are true, but that is 48% of the 44 planted pairs. At the possible line 79 are flagged, 42 are true (53% precision), and 95% of the planted pairs are found. Contact duplicates behave the same way: 21 of 42 at the likely line, 28 of 42 at the possible line, and 14 of 21 same-person-two-emails pairs are missed.
- The three lookalike companies (same name, different country) are not in any plan. Name-only matching would merge all three, and flags 73 pairs of which 39 are different companies.
- All 516 planted field problems were found, on the day they arrived or the first day of the run. This is true by construction and is not a detection rate. The generator and the rules were written together, and each rule tests the same condition that the generator planted. It shows the rules fire on the cases they were written for, and says nothing about problems nobody thought to plant.
- 693 findings were opened: 379 on day 1 and 314 later. 188 were closed by an automatic fix, 183 by an owner and 36 by a merge. 276 are open on day 45.
- 31 merges were applied, each from an approved row, and none failed its check.
- The score is the share of records with no open finding, weighted 0.3 accounts, 0.2 contacts and 0.5 open deals. On day 45 it is 59.65 with no monitor, 63.71 with automatic fixes alone and 79.80 with the full monitor. On day 1 it was 72.38, 76.14 and 76.14.
- The gap between 63.71 and 79.80 comes from owner fixes and admin approvals that are scripted inputs. Nobody here chose to act, so the chart shows how the mechanism feeds a score and not how fast real people respond.

![Score over the 45 days. Owner fixes and merge approvals are scripted inputs.](reports/charts/score_over_time.png)

![Duplicate precision and recall by threshold](reports/charts/duplicate_precision_recall.png)

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Rule catalogue | 27 rules: object, severity, owner role, what breaks downstream, whether an automatic fix is allowed | `rules.yaml` |
| Daily scan | Checks every record, gives each finding a stable id so one problem is one finding with an age | `dqmon/scan.py`, `dqmon/ledger.py` |
| Safe fixes | Whitespace, casing, country and industry spelling, email case. Never names, amounts, owners or dates | `dqmon/fixes.py` |
| Duplicate scoring | Weighted score on five signals, two thresholds, blocking to keep it fast | `dqmon/dups.py` |
| Merge plans | Survivor, field winners, what is lost, what moves. Applied only when approved, then checked | `dqmon/merge.py` |
| Digest | Per owner per day, ranked by severity then by builds broken, capped at 12 lines | `dqmon/digest.py` |
| Score | Share of clean records per object and overall | `dqmon/score.py` |
| Simulation | Three worlds over 45 days, scripted owner edits and admin decisions | `dqmon/sim.py` |
| Validation | Found against planted, per rule, plus duplicate precision and recall | `dqmon/validate.py` |

## Run it

```
python workflows/crm-data-quality-monitor/run.py
python workflows/crm-data-quality-monitor/run.py --monitor-only
python -m pytest workflows/crm-data-quality-monitor -q
```

The first command rebuilds the inputs, runs the three worlds and writes `out/` and `reports/` in under a minute. The second runs only the monitor on the files in `inputs/`. See [RUNNING.md](../../docs/RUNNING.md) and the [glossary](../../docs/GLOSSARY.md). The company is described in [company/README.md](../../company/README.md).

## When it stops working

| Feed or write | How the build notices | What it does | What to check first |
|---|---|---|---|
| Any input file missing | File open fails | Stops with one message naming the file, exit code 2 | The export job that writes the file |
| Empty file, or a missing column | Header check | Stops with a message naming the file or column, exit code 2 | The export column list |
| Malformed row, duplicate id, bad date, non-numeric amount | Row check | Row goes to `out/quarantine.csv` with line and reason, run continues | The quarantine file after each run |
| Arrival for a record that does not exist | Lookup fails | Skipped and logged | Whether the create event was lost |
| Arrival that names a merged-away account | Merge map | Redirected to the survivor | Nothing, this is expected |
| Merge fails its check | Orphan and opt-out check | Records restored, plan marked blocked | The plan row and the check text |
| Approval for a pair with no plan | No matching plan | Ignored | Whether the pair stopped scoring as likely |

## The step to cut

The city signal. Dropping it and rescaling the other weights leaves 43 true and 4 false pairs on the possible list, against 42 true and 37 false with all five. Two likely pairs fall to possible. City earns its place only if real duplicates share a city, and here the generator copied the city into most of them. Dropping the name signal also gives a cleaner possible list (36 true, 0 false) but loses recall, and name is the signal a reader expects, so it stays. See `reports/VALIDATION.md`.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- The planted problems and the answer key come from the same build as the detector, so a high found rate shows the code does what it was written to do. The second implementation in `tests/oracle.py` follows the same written rules and covers 14 of the 23 field rules, so it catches coding slips, not a wrong rule.
- Owner fixes and admin decisions are scripted inputs. The trend shows the monitor's logic, not how real people behave. 197 open findings on day 45 have no scripted owner action.
- Two of three duplicates with little in common are missed. The same person with two email addresses is found only when the phone also matches.
- The rule thresholds (stale at 30 days, amounts from 100 to 1,000,000 EUR, duplicate cut-offs 0.55 and 0.80) were set before the first run and not tuned.
- There is no live CRM connection. Fixes and merges are written to files.

## Decisions a team would need to make

1. Which fields may ever be fixed without a person. Here: spelling and case of country, industry, city and email only.
2. The duplicate cut-offs: 0.80 proposes a merge, 0.55 lists a pair for review.
3. Who approves merges, and whether an owner conflict needs the owner's consent.
4. Whether a do-not-contact person in a live sequence should be removed automatically. Here it is a critical finding for the sequence owner, not a fix.
5. The digest cap (12 lines) and when many findings of one rule collapse into one line (8).
6. Severity per rule, which sets the digest order.
7. How long a deal may sit with no activity before it is stale (30 days here).

## What broke while building it

- A separate review timed the suite at about 165 seconds. The 45-day simulation ran three times and text normalisation and pair scores were recomputed daily. Both are now cached and one run is shared, so the suite takes about 30 seconds of CPU on a quiet machine. No assertion was dropped.
- Breaking the code on purpose showed two untested behaviours: a do-not-contact flag held only by the contact that gets absorbed, and a rejected approval. Neither failed any test. Tests for both were added.
- Reading the results as a sceptic showed that the 516 of 516 found rate is true by construction and that the score gap rests on scripted owner and admin inputs. The results now lead with the duplicate misses and say both plainly.
- The doc tests held a list of real vendor names and the build metadata named a real sequencing product. Both were removed.
- The second implementation of the field rules follows the same written rules and covers 14 of 23. It is now described as a check on coding slips only.
