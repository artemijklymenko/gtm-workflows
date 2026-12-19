# Outbound org maps

*Buying committee maps and first-touch plans for 60 accounts that are not yet customers*

**From my work.** I ran this play on about 500 target accounts: an agent mapped the stakeholders, Exa and HubSpot Breeze signals drove the follow-ups, and the account highlights fed the sequences. Account qualification got 60% faster, and 24% of discovery calls in the pipeline came from it.

## What this does for a revenue team

Sales development reps open cold accounts with a contact list that is stale, duplicated and full of vague titles. This build cleans the list, works out each person's part in a purchase, draws the org chart and names the roles still missing. It then picks the first three people to contact and writes a short opener for the first. Nothing is sent: every opener waits for a person to approve it.

## In short

- Rule: stale, duplicate and suppressed contacts are removed, each title is classed by role, and the first three people to contact are planned with a reason each. Every reporting line is marked given or inferred. Every opener waits for a person to approve it.
- Boundary: a contact record older than 365 days is dropped and a title below 0.6 confidence is left unclear. A signal older than 45 days is ignored. One signal touch per account per 14 days and two per contact per 30 days.
- Decision for a team: which roles each segment needs, whether assistants are contacted or only used as a route, and who approves openers and how fast.
- Result on the synthetic data: full committee found at 15 of 60 accounts, technical evaluator missing at 27. No live model run has been recorded: every score comes from a rules baseline, which reaches 82.2% role accuracy on 180 titles against a bar of 85% and fails.

## The workflow on one page

```mermaid
flowchart TD
  A[Contact list, suppression list, signals] --> B[Remove stale, duplicate and suppressed contacts]
  B --> C[Model step: classify each title]
  C --> D[Build the org chart, marking given and inferred lines]
  D --> E[Check the committee for the segment]
  E --> F[Plan the first three contacts]
  G[Buying signals] --> H[Rate limits]
  H --> F
  F --> I[Model step: draft one opener]
  I --> J{Person approves?}
  J -->|yes| K[Opener written to the outbox stand-in]
  J -->|no| L[Nothing sent]
  F --> M[Notes and tasks written and logged]
```

The same play is also built as a workflow in n8n, in [n8n/](n8n/). It has run there only on pinned sample data.

[![The play on the n8n canvas](n8n/screenshots/canvas.png)](n8n/)

## What it found

- Full committee found at 15 of 60 accounts. The role missing most often is technical evaluator, at 27 of 60.
- 38 accounts get a three-step plan and 22 get fewer, because a role is missing. 9 plan steps go through an assistant.
- Title classification reaches 82.2% role accuracy on 180 titles against a bar of 85%, so it fails. One assistant was classed as a budget owner, against a bar of zero.
- Reporting lines given by the directory are right 93.6% of the time. Inferred lines are right 67.8% of the time, and 45.3% when several people tie.
- Signal follow-up changes the plan least: switching it off changed 0 of 60 entry plans. Reporting-line inference changed 32 of 60 plans, so with only 67.8% right it needs the most care.
- 65 openers were drafted and 61 are still pending approval. Openers pass every check on 20 of 20 cases.

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result.
- No live model run has been recorded. Baseline scores are not model scores. The live run is wired and not run: see `live/live_config.yaml`. Every output carries a label saying it is unvalidated.
- The classifier baseline misses its own bar. The eval set was made harder after a first scoring and is a stress set, not a sample of real directories.
- Inferred lines are often wrong when several people tie. Every one is marked in the map.
- Contacts are personal data. A real run needs a lawful basis, the suppression list and a retention rule.
- Steps 2 and 3 are not drafted. They should use what step 1 learns.

## In a real stack

The contact list, accounts, notes and tasks would live in the CRM (HubSpot or Salesforce), with an enrichment provider (Apollo, Clay or ZoomInfo) as the source and HubSpot Breeze signals, website visitor tracking and Exa for news as the buying signals. Openers would wait in an approval queue before sequences in HubSpot or Apollo send them. The orchestration would sit in a workflow automation tool (n8n or Make), and [n8n/](n8n/) is this play built in one. Sales development leadership would own the committee rules, with revenue operations running the build.

## Run it

```bash
python agents/outbound-org-maps/run.py
python -m pytest agents/outbound-org-maps -q
```

A run rebuilds every output.

## More

- [n8n/](n8n/README.md): the same play as an n8n workflow, with its export and what has and has not run
- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/COVERAGE.md](reports/COVERAGE.md), [reports/EVALS.md](reports/EVALS.md), [reports/CUT.md](reports/CUT.md)
