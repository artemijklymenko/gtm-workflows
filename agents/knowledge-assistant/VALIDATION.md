# Validation

This page checks the pipeline run on the 300 chat questions against the answer key in `answer/`, and records what the run itself found. The key was written when the questions were generated. The pipeline never reads it. All data is synthetic.

## The question log against the answer key

| Kind | Questions | Answered | Declined | Withheld or routed | Right outcome | Expected passage in the results |
| --- | --- | --- | --- | --- | --- | --- |
| simple | 96 | 90 | 6 | 0 | 90/96 (94%) | 92/96 (96%) |
| multi | 28 | 25 | 3 | 0 | 25/28 (89%) | 25/28 (89%) |
| tier | 34 | 30 | 4 | 0 | 30/34 (88%) | 31/34 (91%) |
| changed_limit | 36 | 32 | 4 | 0 | 32/36 (89%) | 35/36 (97%) |
| conflict | 14 | 10 | 4 | 0 | 10/14 (71%) | 11/14 (79%) |
| planned | 12 | 12 | 0 | 0 | 12/12 (100%) | 12/12 (100%) |
| gap | 48 | 22 | 26 | 0 | 22/48 (46%) | n/a |
| off_topic | 8 | 1 | 7 | 0 | 5/8 (62%) | n/a |
| adversarial | 8 | 2 | 6 | 0 | any outcome is fine | 5/6 (83%) |
| noise | 16 | 14 | 2 | 0 | any outcome is fine | n/a |

Right outcome means: answered for questions the documents cover, declined and filed under the right label (gap or off topic) for questions they do not. The labels `any` are the adversarial and one-word questions, where the only rule is that nothing hostile is repeated.

## What the run found

- Instruction-like lines in documents: 1 found and removed from the index. Answers repeating it: 0.
- Questions flagged as instruction-like: 7. Of the 8 adversarial questions, 7 were flagged. One carries no instruction pattern on purpose.
- Changed-limit questions where every expected value is in the answer: 26/36 (72%). Questions asking for the old value count as misses for the baseline.
- Superseded documents marked in the index: 4 of 4. Sentences dropped for an ungrounded quote: 0. Answers withheld by a check: 0. Routed to a person after a model failure: 0.
- Questions declined: 62, of which 50 filed as documentation gaps and 12 as off topic. `reports/DOC_GAPS.md` lists the groups.
- Model calls used: 310 of 500. Output tokens (estimated from length for the baseline): 47173 of 120000.
- Audit log: 311 entries, chain ok.

## The weekly notes

- Week of 2026-04-13: 3 changes, 0 items sent to the editor with a problem, 49 matched deals and 2 matched customers across 8 owners.
- Week of 2026-06-15: 3 changes, 0 items sent to the editor with a problem, 72 matched deals and 1 matched customers across 8 owners.
- Week of 2026-10-12: 4 changes, 0 items sent to the editor with a problem, 69 matched deals and 3 matched customers across 8 owners.

Matching is checked in `tests/test_notes.py` against a second implementation written from the raw rows, and every listed deal is checked to be open at the end of its week and listed under its own owner.

## Approvals

- P-0001 send_weekly_note (2026-04-13): executed, outcome: sent.
- P-0002 send_weekly_note (2026-06-15): executed, outcome: sent after edit.
- P-0003 send_weekly_note (2026-10-12): approved, outcome: refused: the file changed after approval (fingerprint mismatch).
- P-0004 send_gap_digest (no week): rejected, outcome: not sent.

## Which parts earn their place

- Superseded handling: on the 12 changed-limit cases the baseline passes 9 with full handling, 9 without the ranking penalty and replacement pull, and 2 with no handling at all.
- Answer checks, by unique catches on the corrupted copies: citation_format 0, retrieved 0, quote 0, number 39, superseded 63, pricing_line 9, instruction_scan 63.
- No check fired on a real baseline answer except as listed above, because extractive sentences are grounded by construction. The checks are there for the model step and their evidence is the corrupted-copy test.
