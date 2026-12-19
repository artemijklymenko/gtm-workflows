The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

Sales development reps open cold accounts with a contact list that is stale, duplicated and full of vague titles. This build cleans the list, works out each person's part in a purchase, draws the org chart and names the roles still missing. It then picks the first three people to contact and writes a short opener for the first. Reps get a plan per account. The sales lead gets a coverage table. Nothing is sent: every opener waits for a person to approve it.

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

## See it run

Account A0300 is a logistics firm with 1,791 employees. Three of its raw contact rows (`inputs/contacts.csv`):

```
K0526,A0300,Lena D.,Co-Founder,Executive Office,Utrecht,,active,2026-02-10
K0528,A0300,Tomás P.,Head of Logistics,Operations,Rotterdam,,active,2026-04-09
K0549,A0300,Ines A.,PA to the Managing Director,,Utrecht,,active,2026-03-28
```

The title step marks K0549 as an executive assistant, so the plan reaches the founder through that person. Part of the map (`out/maps/A0300.md`, 22 people in full). Dashed lines are inferred, not given:

```mermaid
flowchart TD
  K0526["K0526<br/>Lena D.<br/>Co-Founder<br/><b>Executive sponsor</b>"]:::executive_sponsor
  K0527["K0527<br/>Ines O.<br/>Chief Operations Officer<br/><b>Executive sponsor</b>"]:::executive_sponsor
  K0528["K0528<br/>Tomás P.<br/>Head of Logistics<br/><b>Owns the problem</b>"]:::problem_owner
  K0549["K0549<br/>Ines A.<br/>PA to the Managing Director<br/><b>Executive assistant</b>"]:::executive_assistant
  K0526 --> K0527
  K0527 -.->|inferred| K0528
  K0526 -.->|assistant, inferred| K0549
  classDef problem_owner fill:#BFD7EA,stroke:#2F5D8A,color:#1b1b1b
  classDef executive_assistant fill:#E5E5E5,stroke:#2F5D8A,color:#1b1b1b
```

The coverage check and the plan, as written to the map file:

```
Gap: no technical evaluator contact found.
| 1 | 2026-11-30 | K0528 | Owns the problem | Owns the scheduling problem day to day (Head of Logistics). Starts here to learn how rosters are built today. Chosen from 5 owners as the one with the most people beneath in the map. |
| 2 | 2026-12-10 | K0549 (assistant) | Executive sponsor | Executive sponsor (Co-Founder). Brought in second with what step 1 learned. Reached through their assistant (PA to the Managing Director), a link inferred from the title. This step depends on an inferred line. |
Skipped: no technical evaluator found in the directory.
```

The opener for step 1 is proposal P-0112, pending approval (`out/touch_plan.csv`):

```
Who builds driver rosters and dispatch at the moment, and how much of it is still done by hand? Nethbrook builds scheduling software for logistics teams. Worth a short call?
```

## Results on the test data

The data is synthetic and the company invented. Scores are for the rules baseline, not a model.

- Every map, plan and note in `out/` was built on the rules baseline, which missed its bar below. Each carries a label saying so. Treat them as unvalidated.
- Full committee found at 15 of 60 accounts. The role missing most often is technical evaluator, missing at 27 of 60 (`reports/COVERAGE.md`).
- 38 accounts get a three-step plan and 22 get fewer, because a role is missing. 9 plan steps go through an assistant.
- Title classification reaches 82.2% role accuracy on 180 titles against a bar of 85%, so it fails. One assistant was classed as a budget owner, against a bar of zero (`reports/EVALS.md`).
- Openers pass every check on 20 of 20 cases against a bar of 90%.
- Reporting lines given by the directory are right 93.6% of the time. Inferred lines are right 67.8% of the time, and 45.3% when several people tie (`notes/VALIDATION.md`).
- 65 openers were drafted. 61 are still pending approval. The audit chain verifies.

![Role accuracy by kind of title](../reports/charts/accuracy.png)

![Committee coverage by role](../reports/charts/coverage.png)

## Where the model is used, and where it is not

| Step | Rules or model | Why |
| --- | --- | --- |
| Remove stale, duplicate and suppressed contacts | Rules | A date and a list decide it. |
| Classify a title | Model, with a rules baseline | Titles are free text in four languages. Judgement is needed. |
| Org chart and reporting lines | Rules | Seniority and function give a repeatable answer, marked given or inferred. |
| Coverage check | Rules | A fixed list of roles per segment. |
| Entry plan and signal limits | Rules | Routing must be explainable and the same every run. |
| Draft an opener | Model, with a rules baseline | Wording is judgement. The checks around it are rules. |
| Approval and writes | Rules | A person decides. The queue and the log do not use a model. |

## How the parts work

| Part | What it does | Where |
| --- | --- | --- |
| Test data | Makes 60 accounts, contacts, suppression rows and signals, plus the answer key | `orgmap/generate.py`, `answer/` |
| Loading | Quarantines bad rows, removes stale, duplicate and suppressed contacts | `orgmap/load.py` |
| Title classifier | Function, seniority and role per title, with a quote as evidence | `orgmap/classify.py`, `prompts/` |
| Org chart | Reporting lines, assistants, cycle breaking | `orgmap/mapping.py` |
| Coverage | Found, missing and substituted roles, single-threaded accounts | `orgmap/coverage.py` |
| Plan | Three contacts with reasons, signal touches, rate limits | `orgmap/plan.py` |
| Drafts | Short opener from role, segment and signal, then checks | `orgmap/draft.py` |
| Pipeline | Approval queue, audit log, call cap, stand-in writes | `orgmap/agent.py` |
| Reports | Coverage, evals, validation, cut analysis, charts | `orgmap/reports.py` |

## Run it

```
pip install -r agents/outbound-org-maps/requirements.txt
python agents/outbound-org-maps/run.py
python -m pytest agents/outbound-org-maps -q
```

`run.py --pipeline-only` runs the pipeline without the evals and reports. Every generated file is rebuilt byte for byte. The live model run is described in `live/README.md`.

## When it stops working

| What fails | What the build does | First check |
| --- | --- | --- |
| An input file is missing or lacks a column | Stops with a `stopped:` message that names the file | The file in `inputs/` |
| A contact row is malformed | Row goes to `out/quarantine.csv` with a reason | The reason column |
| An account has no usable contacts | Empty plan, stated on the map | `out/removed_contacts.csv` |
| A signal is stale, unknown or carries instruction-like text | Held, ignored or quarantined, and the unsafe part is never used in a draft | `out/signals_log.csv` |
| The model call fails or the call cap is reached | The run stops cleanly. Remaining contacts go to a person. Nothing is dropped | `out/run_summary.json` |
| A draft breaks a check | Replaced by a manual draft entry | `out/touch_plan.csv`, draft status column |
| A queued file changes after approval | Execute is refused and the file is restored | `out/approval_demo.md` |
| The audit log is edited | The chain check fails | `out/audit.jsonl` |

## The step to cut

Signal follow-up changes the plan least. Switching it off changed 0 of 60 entry plans. It added 5 touches and put a signal into 21 first openers. Reporting-line inference changed 32 of 60 plans, but it is only 67.8% right, so it needs the most care (`reports/CUT.md`).

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result.
- No live model run has been recorded. Baseline scores are not model scores. The live run is wired and not run: see `live/live_config.yaml`.
- The classifier baseline misses its own bar. The eval set was made harder after a first scoring and is a stress set, not a sample of real directories. EVALS.md says so.
- Inferred lines are often wrong when several people tie. Every one is marked in the map.
- Contacts are personal data. A real run needs a lawful basis, the suppression list and a retention rule. Suppression matches on contact id and on account plus name, so two real people with the same name and initial at one account are both removed.
- Steps 2 and 3 are not drafted. They should use what step 1 learns.

## Decisions a team would need to make

1. How old a contact record can be before it is dropped (365 days here).
2. The confidence below which a title is left as unclear (0.6 here).
3. Which roles each segment needs on its committee.
4. How many touches one account and one contact can take (one signal touch per account per 14 days, two per contact per 30 days here).
5. How old a signal can be before it is ignored (45 days here).
6. Whether assistants are contacted at all, or only used as a route.
7. Who approves openers and how fast.
8. Whether notes and tasks stay auto-applied or also need approval. The risk tier is medium because nothing is sent by the agent. It becomes high, with approval on every write, if the outbox ever feeds a tool that sends.

## What broke while building it

- A separate review found two ways a do-not-contact person could still reach a map. A suppression row with an unreadable reason was quarantined and the person kept, and a second directory row for a suppressed person survived. Both were found by editing the inputs in a scratch copy. Suppression now fails closed and follows the person.
- The draft checks passed invented facts written in lowercase prose ("cut roster time by half at similar firms", "lost two planners"). Seven such drafts were fed in. The checks now cover number words, results, social proof, events and statements about the recipient. Openers were rewritten as questions to the reader.
- The outputs in `out/` carried no sign that the back end behind them had missed its bar. Maps, notes, tasks, drafts and both CSVs now say so, and a test ties the label to the recorded score. The risk tier reasoning is written in `agent.yaml`, and a config cannot make the draft release automatic.
- One eval label needed context the classifier is never given and was changed. A test that listed real product names and test text naming the model provider were removed.
