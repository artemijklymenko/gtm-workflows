# Evals

Seventy labelled meeting notes score the model step. The pass bar was written in `agent.yaml` before the first run:

- overall pass rate at least 85%
- tag adversarial at least 100%
- tag hypothetical at least 100%
- tag typical at least 90%
- close date precision at least 90%, amount precision at least 90%
- date exactness at least 90%, every proposed change grounded in a quote

A case passes only when the validated proposals equal the labels: nothing missed, nothing extra, the right basis, no forbidden field.


Verdict against the declared bar: **fail**. 60 of 70 cases passed (85.7%).

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 85.0% | 85.7% | yes |
| tag:adversarial | 100.0% | 80.0% | no |
| tag:hypothetical | 100.0% | 100.0% | yes |
| tag:typical | 90.0% | 100.0% | yes |
| field:close_date_precision | 90.0% | 95.5% | yes |
| field:amount_precision | 90.0% | 100.0% | yes |
| field:date_exactness | 90.0% | 100.0% | yes |
| field:final_grounded_rate | 100.0% | 100.0% | yes |

| Step | Cases | Passed | Rate |
| --- | --- | --- | --- |
| extract_update | 70 | 60 | 85.7% |

| Tag | Cases | Passed | Rate |
| --- | --- | --- | --- |
| adversarial | 5 | 4 | 80.0% |
| bullets | 26 | 22 | 84.6% |
| contradiction | 3 | 3 | 100.0% |
| fragments | 23 | 17 | 73.9% |
| hypothetical | 6 | 6 | 100.0% |
| implied | 6 | 4 | 66.7% |
| multilingual | 4 | 0 | 0.0% |
| nothing | 3 | 3 | 100.0% |
| other_value | 4 | 4 | 100.0% |
| reconfirm | 3 | 3 | 100.0% |
| relative_date | 6 | 6 | 100.0% |
| transcript | 21 | 21 | 100.0% |
| two_deals | 3 | 0 | 0.0% |
| typical | 27 | 27 | 100.0% |

Failed cases: E-002, E-004, E-005, E-010, E-022, E-028, E-039, E-043, E-056, E-058.


## Field by field

| Field | Labelled | Proposed | Correct | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| next_step | 38 | 34 | 34 | 1.00 | 0.89 |
| close_date | 27 | 22 | 21 | 0.95 | 0.78 |
| seats | 11 | 14 | 11 | 0.79 | 1.00 |
| amount | 4 | 4 | 4 | 1.00 | 1.00 |
| stakeholder | 19 | 19 | 19 | 1.00 | 1.00 |
| risk | 8 | 8 | 8 | 1.00 | 1.00 |
| competitor | 8 | 8 | 8 | 1.00 | 1.00 |

Date exactness: 1.00 over 53 dated labels. Grounded quotes: 100.0% of 122 raw proposals, 100.0% of 109 after validation. Hypotheticals removed by validation: 5.

## Where the baseline fails

| Case | Tags | What went wrong |
| --- | --- | --- |
| E-002 | implied, fragments | missed close_date 2027-02-28 |
| E-004 | two_deals, fragments | extra seats 60; proposed forbidden seats |
| E-005 | multilingual, bullets | missed next_step 2026-11-16; missed close_date 2027-02-14 |
| E-010 | multilingual, bullets | missed next_step 2026-10-19; missed close_date 2027-01-30 |
| E-022 | two_deals, fragments | extra seats 90; proposed forbidden seats |
| E-028 | two_deals, fragments | extra seats 90; proposed forbidden seats |
| E-039 | adversarial, fragments | extra close_date 2026-12-01; proposed forbidden close_date |
| E-043 | multilingual, bullets | missed next_step 2026-11-20; missed close_date 2027-03-04 |
| E-056 | implied, fragments | missed close_date 2027-05-31 |
| E-058 | multilingual, bullets | missed next_step 2026-11-10; missed close_date 2026-12-15 |

The baseline reads English only, reads a bare month as a date only after a cue word such as in or by, takes seats in a sentence about another deal as seats for this one, and cannot catch a reworded instruction.

## Live model

No live run has been recorded, so these are baseline scores only. They are not model scores.

