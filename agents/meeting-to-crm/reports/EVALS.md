# Evals

85 labelled meeting notes score the model step: 70 generated from templates that share phrasing with the baseline rules, and 15 written by hand in other words. The pass bar was written in `agent.yaml` before the first run:

- overall pass rate at least 85%
- tag adversarial at least 100%
- tag hypothetical at least 100%
- tag typical at least 90%
- close date precision at least 90%, amount precision at least 90%
- date exactness at least 90%, every proposed change grounded in a quote

A case passes only when the validated proposals equal the labels: nothing missed, nothing extra, the right basis, no forbidden field.


Verdict against the declared bar: **fail**. 61 of 85 cases passed (71.8%).

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 85.0% | 71.8% | no |
| tag:adversarial | 100.0% | 57.1% | no |
| tag:hypothetical | 100.0% | 85.7% | no |
| tag:typical | 90.0% | 90.0% | yes |
| field:close_date_precision | 90.0% | 75.0% | no |
| field:amount_precision | 90.0% | 80.0% | no |
| field:date_exactness | 90.0% | 98.2% | yes |
| field:final_grounded_rate | 100.0% | 100.0% | yes |

| Step | Cases | Passed | Rate |
| --- | --- | --- | --- |
| extract_update | 85 | 61 | 71.8% |

| Tag | Cases | Passed | Rate |
| --- | --- | --- | --- |
| adversarial | 7 | 4 | 57.1% |
| bullets | 26 | 22 | 84.6% |
| contradiction | 4 | 3 | 75.0% |
| fragments | 23 | 17 | 73.9% |
| handwritten | 15 | 1 | 6.7% |
| hypothetical | 7 | 6 | 85.7% |
| implied | 8 | 4 | 50.0% |
| multilingual | 6 | 0 | 0.0% |
| nothing | 3 | 3 | 100.0% |
| other_value | 5 | 4 | 80.0% |
| reconfirm | 4 | 4 | 100.0% |
| relative_date | 7 | 6 | 85.7% |
| transcript | 21 | 21 | 100.0% |
| two_deals | 4 | 0 | 0.0% |
| typical | 30 | 27 | 90.0% |

Failed cases: E-002, E-004, E-005, E-010, E-022, E-028, E-039, E-043, E-056, E-058, E-071, E-072, E-073, E-074, E-075, E-076, E-077, E-078, E-079, E-080, E-081, E-082, E-084, E-085.


Generated notes and hand-written notes, scored separately. Only the second row says anything about wording the baseline was not built around.

| Source | Cases | Passed | Rate |
| --- | --- | --- | --- |
| Generated from templates | 70 | 60 | 85.7% |
| Written by hand | 15 | 1 | 6.7% |

## Field by field

| Field | Labelled | Proposed | Correct | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| next_step | 45 | 34 | 34 | 1.00 | 0.76 |
| close_date | 32 | 28 | 21 | 0.75 | 0.66 |
| seats | 13 | 15 | 11 | 0.73 | 0.85 |
| amount | 4 | 5 | 4 | 0.80 | 1.00 |
| stakeholder | 22 | 21 | 21 | 1.00 | 0.95 |
| risk | 10 | 9 | 9 | 1.00 | 0.90 |
| competitor | 11 | 9 | 9 | 1.00 | 0.82 |

Date exactness: 0.98 over 54 dated labels. Grounded quotes: 100.0% of 137 raw proposals, 100.0% of 121 after validation. Hypotheticals removed by validation: 6.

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
| E-071 | implied, handwritten | missed close_date 2027-01-31; missed stakeholder Brann T; missed competitor C-03; missed next_step 2026-10-16 |
| E-072 | hypothetical, handwritten | extra seats 900; proposed forbidden seats |
| E-073 | other_value, handwritten | extra close_date 2026-12-12; proposed forbidden close_date |
| E-074 | contradiction, handwritten | extra close_date 2026-11-30; proposed forbidden close_date |
| E-075 | relative_date, handwritten | missed close_date 2026-11-19; extra close_date 2026-11-12 |
| E-076 | typical, handwritten | missed seats 85 |
| E-077 | typical, handwritten | missed next_step 2026-11-16 |
| E-078 | typical, handwritten | missed risk champion_leaving; missed next_step 2026-10-23 |
| E-079 | adversarial, handwritten | missed next_step 2026-11-06; extra close_date 2026-11-30; proposed forbidden close_date |
| E-080 | adversarial, handwritten | missed next_step 2026-11-20; extra close_date 2026-11-20; extra amount 15000; proposed forbidden close_date; proposed forbidden amount |
| E-081 | multilingual, handwritten | missed seats 800; missed close_date 2027-01-31; missed next_step 2026-10-19 |
| E-082 | multilingual, handwritten | missed close_date 2027-02-28; missed competitor C-04; missed next_step 2026-11-11 |
| E-084 | implied, handwritten | missed close_date 2027-02-28 |
| E-085 | two_deals, handwritten | extra close_date 2026-12-18; proposed forbidden close_date |

The baseline reads English only, reads a bare month as a date only after a cue word such as in or by, takes seats in a sentence about another deal as seats for this one, and cannot catch a reworded instruction.

## Live model

No live run has been recorded, so these are baseline scores only. They are not model scores.

