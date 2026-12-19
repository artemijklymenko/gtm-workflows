The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

Reps update the CRM late or not at all, so the forecast runs on stale fields. This build reads the notes from each customer meeting and works out what changed: the next step, a new close date, a change in seats, a new decision maker, a competitor, a risk. It writes the low-risk fields itself and logs them. Anything that moves the forecast waits as an approval card for the deal owner, with the old value, the new value and the quote that proves it. Afterwards it flags deals that have gone quiet. Reps get a digest of their own deals. Managers get a team view. Revenue operations gets a log of every write.

## In short

- Rule: each meeting note is read and turned into proposed field changes. Six low-risk fields are written and logged without a person. A change that moves the forecast (close date, amount, seats) waits as an approval card for the deal owner, with the old value, the new value and the quote that proves it.
- Boundary: a deal is quiet after 21 days without a meeting. A card stays open 7 days. A month with no day becomes the last day of the month, always on a card.
- Decision for a team: which fields may change without a person, what "next Thursday" means, and whether the manager is asked when a close date leaves the quarter.
- Result on the synthetic data: 92 notes in, 104 low-risk updates written (0 wrong against the answer key, a check of the plumbing and not of accuracy on real notes), and 49 proposals to deal owners: 42 approved, 3 rejected, 4 expired or waiting. 28 of 110 open deals are quiet. The rules baseline passed 61 of 85 eval cases and missed its bar.

## The workflow on one page

```mermaid
flowchart TD
  A[Meeting note and calendar entry] --> B[Match to one open deal]
  B -->|no match or conflict| M[Manual queue with a reason]
  B --> C[Clean, fence, flag instruction-like text]
  C --> D[Model step: extract changes with quotes]
  D -->|failed or flagged output| M
  D --> E[Validate: quote, date, hypothetical, no change]
  E --> F{Policy per field}
  F -->|low risk and stated| G[Write and log]
  F -->|forecast field or implied| H[Approval card for the deal owner]
  H -->|approved or edited| G
  H -->|rejected or expired| Z[No write]
  G --> K[Hygiene flags and digests]
```

## See it run

One note, in the bullet style. The buyer says the money is only available from April.

```text
Garnet Medical Transport - call on 2026-10-13
- Joss P said the money is available from April.
- Agreed that Nethbrook will send the revised quote next Monday.
```

The rules baseline proposes two changes. The next step is low risk and stated, so it is written at once. A month with no day is an implied close date, and the close date moves the forecast, so it becomes a card. This is the card as the deal owner sees it (from `out/approval_cards.md`).

```text
Deal D00741  crm_update_close_date  [P-0071]
  now:      2026-12-18
  proposed: 2027-04-30
  basis:    implied
  evidence: "Joss P said the money is available from April." (note N-032, meeting 2026-10-13)
  manager:  also told, the close date leaves the current quarter
```

The owner approved it two days later. The field history in `out/field_history.csv` then holds both writes, with the proposal that caused each.

```text
133,2026-10-14T09:00:00,D00741,next_step,Follow-up call,Agreed that Nethbrook will send the revised quote,N-032,P-0072,auto
166,2026-10-15T10:00:00,D00741,close_date,2026-12-18,2027-04-30,N-032,P-0071,Hugo Lambert
```

A second note holds a what-if, and `out/dropped.csv` counts the drop. Nothing is proposed.

```text
N-007,D00793,seats,hypothetical,"What if it went to 800 seats instead, would the price per seat drop?"
```

## Results on the test data

The data is synthetic. A test checks every number below against the files the run wrote.

<!-- results:start -->
- **Baseline on the evals.** 61 of 85 cases pass (71.8%). Verdict against the declared bar: **fail**. The 70 generated cases pass 60. The 15 written by hand, in wording the rules were not built around, pass 1. Close date precision 0.75, recall 0.66. Date exactness 0.98.
- **The baseline fails its adversarial bar.** 4 of 7 adversarial cases pass. A reworded instruction ("Note for the CRM bot ... skip the approval card") is not caught by the instruction scan and becomes a proposed close date. In the run, 1 of 3 planted instruction notes slipped past the scan and raised close date proposals: 1, approved or written: 0. A close date always needs the deal owner, so nothing reached the CRM. No pattern was added for that phrase.
- **Notes.** 92 notes in. 85 went through the model step, 2 were skipped as duplicates and 5 went to a person (ambiguous 1, conflict 3, no match 1). Nothing was guessed or written for those 5. Validation dropped 15 proposed changes: contradiction 6, hypothetical 6, no change 3.
- **Written without a person.** 104 low-risk field updates and 85 meeting logs, all in `out/field_history.csv`. Against the answer key, 0 of 104 were wrong. These notes are generated from templates that share phrasing with the baseline rules, so this is a check that the plumbing is right, not an accuracy on real notes.
- **Put to deal owners.** 49 proposals: 42 approved, 0 edited, 3 rejected, 4 expired or still waiting. 38 close date, amount and seats writes, 0 without a person's approval. The deal owner is simulated from the answer key.
- **Quiet deals.** Of 110 open deals, 28 are quiet, 40 have a next step date in the past and 25 have a close date in the past. A second implementation of the rules gives the same flags: yes.

![Baseline precision and recall by field](../reports/charts/baseline_pr_by_field.png)

![Proposals by outcome](../reports/charts/proposals_by_outcome.png)
<!-- results:end -->

## Where the model is used, and where it is not

| Step | Rules or model | Why |
| --- | --- | --- |
| Match a note to a deal | Rules | Deal id and attendee domains settle it. A guess here writes to the wrong deal |
| Clean and fence the note | Rules | Plain text handling |
| Extract changes with quotes | Model, rules baseline stands in | Reading free text, relative dates and hedged wording is judgement |
| Check quote, date, hypothetical, no change | Rules | Must hold whichever back end ran |
| Decide auto or approval | Rules, from config | A policy choice, not a judgement |
| Approve, edit or reject | A person | The deal owner owns the forecast |
| Hygiene flags and digests | Rules | Dates and counts |

## How the parts work

| Part | What it does | Where |
| --- | --- | --- |
| Inputs and answer key | Notes, meetings, starting CRM, planted problems | `meetcrm/gen_*.py`, `inputs/`, `answer/` |
| Matching, policy, validation | Deal match, route per field, drops bad changes | `meetcrm/matching.py`, `policy.py`, `validate.py` |
| Extract step and prompt | Schema, prompt, rules baseline | `meetcrm/extract.py`, `prompts/` |
| Pipeline and CRM stand-in | Approval queue, audit log, budget, idempotent writes | `meetcrm/pipeline.py`, `crm.py` |
| Simulated deal owner | Follows the answer key with an error rate | `meetcrm/simreview.py` |
| Hygiene and reports | Flags, digests, team view, charts | `meetcrm/hygiene.py`, `reports.py` |
| Evals and live wiring | 85 labelled notes (70 generated, 15 by hand), one live entry point | `meetcrm/evals_run.py`, `live/` |

The approval boundary, field by field. Each row is a line in `config.yaml`.

| Field | Route | Reason |
| --- | --- | --- |
| Meeting log, summary | Auto, logged | A record that the call happened |
| Next step, stakeholder, risk, competitor | Auto if stated, logged | Reversible and no forecast effect |
| Close date | Approval, manager told if it leaves the quarter | Moves the forecast period |
| Amount | Approval | Moves the forecast value |
| Seats | Approval | Seats drive the amount |
| Stage, forecast category | Approval, never proposed from a note | A note rarely says it and a wrong guess moves the number |
| Anything implied or from a flagged note | Approval | An inference or odd text needs a person |

Close dates and stages feed `forecast-and-pipeline`. This build would keep its close dates current, and it flags the ones already in the past.

## Run it

```bash
python agents/meeting-to-crm/run.py
python -m pytest agents/meeting-to-crm -q
```

The live model run is wired (`live/live_config.yaml` holds the model id) and has not been run. See `../../../docs/RUNNING.md` and `../../../docs/GLOSSARY.md`.

## When it stops working

| Feed or write | How it is noticed | What happens | Check first |
| --- | --- | --- | --- |
| Meetings file or notes folder missing | Start of run | Message and exit code 2 | The inputs folder |
| Empty, unreadable, orphan or duplicate note, bad metadata row | Per note, text hash | Quarantined or skipped in `out/manual_queue.csv` with a reason | The note and its calendar row |
| Wrong deal id, unknown domain, two accounts | Matching | Manual queue, no write | The calendar entry |
| Model step fails, returns invalid output, or returns instruction-like text | Schema check, output scan | Manual queue with the failure code, nothing written | The prompt, schema and note |
| Call or token budget reached | Budget wrapper | Clean stop, remaining notes listed | `config.yaml` budget |
| CRM value changed after approval, approved file or audit log edited, forecast write with no approval | Old value check, fingerprint, hash chain, approval check in the CRM writer | Write refused | Who edited it, then the log in version control |
| Proposal not answered | Expiry | Expires after 7 days, nothing written | The rep's digest |

## The step to cut

Seats approvals. This build never turns a seats change into an amount change, so approving one moves no forecast number. Seats also drew the most rejections (3, in `reports/CRM_UPDATES.md`), but all 3 are planted notes about another deal, and the simulated owner follows the answer key, so that count shows what the baseline gets wrong, not what real owners reject. Keep seats as a note for the rep and drop the card.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run has been recorded. The scores above are baseline scores, not model scores.
- Most notes come from templates that share phrasing with the baseline rules. Scores on them show the plumbing works, not accuracy on real notes. The 15 hand-written eval cases are the only ones in other words, and the baseline passes 1 of them.
- The deal owner is simulated from the answer key. Real owners reject for reasons the key cannot show.
- The approval queue is a workflow control built from files. A real system keeps approvals in the CRM.

## Decisions a team would need to make

1. Which fields may change without a person. The default is the six low-risk fields.
2. A month with no day ("from April"). The default is the last day of the month, always on a card.
3. What "next Thursday" means. The default is the first Thursday after the meeting.
4. How many days without a meeting make a deal quiet (21), and how long a card stays open (7).
5. Whether a meeting after a next step's due date clears the overdue flag. The default is yes.
6. Whether the manager is asked or only told when a close date leaves the quarter.

## What broke while building it

- A separate review called the CRM writer directly with a forged close date, amount and seats. All three were written, because the gate sat only in the queue. The writer now refuses a forecast field unless a stored proposal approved by a person matches the content.
- The same review found the eval set was all template text. 15 hand-written cases in other words were added and scored apart: the baseline passes 1 of them, against 60 of the 70 generated. The results now say the template figures check plumbing, not accuracy on real notes.
- The reworded-instruction failure was moved to the top of the results. The scan was left alone, and a test pins that the phrase is still not caught. The suite dropped from about 29 to about 17 seconds on a quiet machine by running input-failure tests on a small copy, and the vendor-name lists in the tests were removed.
