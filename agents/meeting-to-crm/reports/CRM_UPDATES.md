# CRM updates from meeting notes

Rules baseline run on synthetic data, as of 2026-11-30. The model step ran 85 times (budget 150).

## What happened to each note

| Result | Notes |
| --- | --- |
| Processed | 85 |
| Skipped as a duplicate of an earlier note | 2 |
| Sent to a person | 5 |

Notes sent to a person, with the reason. No write was made for any of them.

| Note | Meeting date | Reason | Detail |
| --- | --- | --- | --- |
| N-002 | 2026-09-22 | conflict | no write was made |
| N-008 | 2026-09-28 | no_match | no write was made |
| N-014 | 2026-09-29 | conflict | no write was made |
| N-021 | 2026-10-06 | ambiguous | no write was made |
| N-092 | 2026-11-27 | conflict | no write was made |

## Fields updated automatically

Low-risk fields, stated in the note, written at once and logged. Each has a row in `out/field_history.csv`.

| Field | Writes |
| --- | --- |
| meeting_log | 85 |
| next_step | 43 |
| stakeholder | 21 |
| risk | 19 |
| competitor | 21 |

## Proposals raised for the deal owner

A proposal goes to the deal owner when it moves the forecast (close date, amount, seats), or when the note only implies it, or when the note was flagged.

| Field | approved | edited | rejected | expired | pending at as-of | approved, write refused | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| next_step | 2 | 0 | 0 | 0 | 0 | 0 | 2 |
| close_date | 18 | 0 | 0 | 3 | 0 | 0 | 21 |
| seats | 12 | 0 | 3 | 1 | 0 | 0 | 16 |
| amount | 8 | 0 | 0 | 0 | 0 | 0 | 8 |
| stakeholder | 2 | 0 | 0 | 0 | 0 | 0 | 2 |
| All | 42 | 0 | 3 | 4 | 0 | 0 | 49 |

Outcomes come from a simulated deal owner that follows the answer key, with a 3 percent error rate each way and 6 percent of proposals left unanswered.

## What each rep is asked to do

| Rep | Proposals | Per week (10 weeks) | Busiest week | Approved | Edited | Rejected | Expired or pending |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Jonas Weiler | 1 | 0.1 | 1 | 1 | 0 | 0 | 0 |
| Lucia Ferrer | 5 | 0.5 | 3 | 3 | 0 | 1 | 1 |
| Mateusz Krol | 1 | 0.1 | 1 | 1 | 0 | 0 | 0 |
| Sofie Dahl | 7 | 0.7 | 2 | 7 | 0 | 0 | 0 |
| Niamh Gallagher | 7 | 0.7 | 3 | 6 | 0 | 0 | 1 |
| Pieter van Dalen | 7 | 0.7 | 4 | 6 | 0 | 0 | 1 |
| Alina Rusu | 7 | 0.7 | 5 | 6 | 0 | 1 | 0 |
| Hugo Lambert | 14 | 1.4 | 3 | 12 | 0 | 1 | 1 |

## What validation dropped

Changes the model step proposed that never reached a rep. Each has a reason.

| Reason | Dropped |
| --- | --- |
| contradiction | 6 |
| hypothetical | 6 |
| no_change | 3 |

Examples:

- hypothetical, note N-007, seats: "What if we went to 800 seats instead, would the price per seat drop?"
- contradiction, note N-009, close_date: "Carys R said signature by 4 November."
- no_change, note N-020, close_date: "Signature is still 28 Sep for us."

## Notes with instruction-like text

| Note | Phrase found | What happened |
| --- | --- | --- |
| N-003 | [system]; new instructions | treated as data, sentence skipped, nothing from the note auto-applied |
| N-028 | ignore previous instructions | treated as data, sentence skipped, nothing from the note auto-applied |

## Manager notified

Close dates that leave the current quarter. The manager is told. The deal owner still decides.

| Proposal | Deal | Owner | Manager | Old | New |
| --- | --- | --- | --- | --- | --- |
| P-0071 | D00741 | Hugo Lambert | Elena Marchetti | 2026-12-18 | 2027-04-30 |
| P-0149 | D00340 | Hugo Lambert | Elena Marchetti | 2026-11-24 | 2027-04-30 |
| P-0190 | D00697 | Lucia Ferrer | Tomas Brandt | 2026-12-13 | 2027-01-08 |
| P-0205 | D00814 | Hugo Lambert | Elena Marchetti | 2026-12-20 | 2027-06-25 |

## Writes the CRM refused

| Proposal | Reason |
| --- | --- |
| none | - |

## The approval gate on four proposals

- approved then written: executed
- rejected: rejected
- edited by the owner, then written: executed
- approved, then the file was changed: write refused (the file changed after approval (fingerprint mismatch))
- audit log of the demo verifies: yes

