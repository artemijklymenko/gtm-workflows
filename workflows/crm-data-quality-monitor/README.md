# CRM data quality monitor

*A daily CRM data check that fixes what is safe and routes the rest to its owner*

**From my work.** I rebuilt and owned a Salesforce org end to end, and manual reporting and data clean-up fell by about 40%.

## What this does for a revenue team

Reports, forecasts and automations all read the CRM, and its data decays daily. A clean-up project fixes it once and it rots again. This build is the standing control. It scans every day against 27 rules, fixes the safe defects itself, writes merge plans for duplicates that an admin must approve, and sends each owner a ranked digest. RevOps gets a merge queue and a score.

## In short

- Rule: 27 rules, each naming the build in this repo that breaks when it is violated. Safe fixes cover spelling and case only. Duplicates are scored on five signals, with a merge proposed at 0.80 and a pair listed for review at 0.55.
- Boundary: the build never changes names, amounts, owners or dates. A merge runs only from an approved plan and is then checked. There is no live CRM connection, so fixes and merges are written to files.
- Decision for a team: which fields may be fixed without a person, the two duplicate cut-offs, who approves merges, and the digest cap (12 lines).
- Result on the synthetic data: at the likely line the duplicate check flags 21 account pairs, all true, but finds only 48% of the 44 planted pairs. 31 merges were applied, each from an approved plan.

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

## What it found

The data is synthetic and the company is invented. The imperfect results come first.

- Account duplicates are only half found at the line where a merge is proposed: 21 pairs flagged, all true, which is 48% of the 44 planted pairs. At the possible line 79 are flagged, 42 are true (53% precision), and 95% of the planted pairs are found.
- Contact duplicates behave the same way: 21 of 42 at the likely line, 28 of 42 at the possible line, and 14 of 21 same-person-two-emails pairs are missed. Name-only matching would merge three lookalike companies and flags 73 pairs of which 39 are different companies.
- All 516 planted field problems were found. This is true by construction, not a detection rate, because the generator and the rules were written together.
- 693 findings were opened: 188 closed by an automatic fix, 183 by an owner and 36 by a merge. 276 are open on day 45. 31 merges were applied and none failed its check.
- On day 45 the score is 59.65 with no monitor, 63.71 with automatic fixes alone and 79.80 with the full monitor.
- The gap between 63.71 and 79.80 comes from owner fixes and admin approvals that are scripted inputs. 197 open findings on day 45 have no scripted owner action.

![Score over the 45 days. Owner fixes and merge approvals are scripted inputs.](reports/charts/score_over_time.png)

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- The planted problems and the answer key come from the same build as the detector, so a high found rate shows the code does what it was written to do. The second implementation in `tests/oracle.py` follows the same written rules and covers 14 of the 23 field rules, so it catches coding slips, not a wrong rule.
- Owner fixes and admin decisions are scripted inputs. The trend shows the monitor's logic, not how real people behave. 197 open findings on day 45 have no scripted owner action.
- Two of three duplicates with little in common are missed. The same person with two email addresses is found only when the phone also matches.
- The rule thresholds (stale at 30 days, amounts from 100 to 1,000,000 EUR, duplicate cut-offs 0.55 and 0.80) were set before the first run and not tuned.
- There is no live CRM connection. Fixes and merges are written to files.

## In a real stack

The scan would read the account, contact and deal objects in the CRM (HubSpot or Salesforce) daily, and safe fixes and approved merges would be written back to them. Sequences in HubSpot or Apollo matter because a do-not-contact person in a live sequence is a critical finding, and the user directory says who owns each record and who may approve a merge. Revenue operations would own the rules and the merge queue, with sales management reading the digests.

## Run it

```
python workflows/crm-data-quality-monitor/run.py
python -m pytest workflows/crm-data-quality-monitor -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [notes/CHANGELOG.md](notes/CHANGELOG.md).
- [reports/VALIDATION.md](reports/VALIDATION.md), [reports/DATA_QUALITY.md](reports/DATA_QUALITY.md).
