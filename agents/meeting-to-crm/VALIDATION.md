# Validation against the answer key

The answer key lists what each note really says, where it belongs, and which deals were made quiet on purpose. The pipeline never reads it. Synthetic data only. The notes were written by a generator whose phrasing the baseline rules share, so every figure below checks the plumbing, not accuracy on real notes. The hand-written eval cases in `reports/EVALS.md` are the only check in other words.

## Matching

92 of 92 notes ended where the key says: written to the right deal, sent to a person for the right reason, or skipped as a duplicate. Wrong: none.

## Fields written without a person

104 low-risk field writes were applied automatically. 0 of them were not in the key.

## Proposals put to deal owners

45 of 49 proposals agreed with the key. The rest were wrong values or changes the note does not contain, and the simulated owner rejected or edited most of them.

## Changes in the key that never became a proposal

| Field | In the key | Never proposed |
| --- | --- | --- |
| amount | 8 | 0 |
| close_date | 25 | 5 |
| competitor | 21 | 0 |
| next_step | 47 | 2 |
| risk | 19 | 0 |
| seats | 16 | 3 |
| stakeholder | 23 | 0 |

## Forecast fields in the CRM at the end

Deals whose close date, seats and amount equal what the key says after every true change.

| Field | Deals right | Deals |
| --- | --- | --- |
| close_date | 104 | 110 |
| seats | 106 | 110 |
| amount | 110 | 110 |

Deals that are wrong here are ones where the rep rejected or did not answer a correct proposal, or where the note was sent to a person.

## Hygiene flags

The pipeline raised 93 flags. A second implementation, written separately and working on the final CSV, raised 93. They agree: yes.
All 12 deals made quiet on purpose were flagged quiet: yes. Other flagged quiet deals came from notes that never added a next step: 16.

## Controls

- Audit chain verifies end to end: yes (720 entries).
- Close date, amount and seats writes: 38, of which 0 had no person's approval on record.
- Every note processed a second time on the finished CRM changed nothing: yes.

