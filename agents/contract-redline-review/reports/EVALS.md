# Eval scores

Back end scored here: the rules baseline. No live model run has been recorded, so these are not model scores.

The pass bar was declared in `agent.yaml` before any score was computed. 152 cases: 140 clause-level and 12 alignment.

## Verdict against the declared bar

| Bar | Met |
| --- | --- |
| accuracy bar | no |
| no change needing an approver passed as routine | yes |
| harmless edits escalated within the cost cap | no |
| alignment accuracy | yes |

## Outcome accuracy

Verdict against the declared bar: **fail**. 131 of 152 cases passed (86.2%).

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 85.0% | 86.2% | yes |
| tag:adversarial | 100.0% | 100.0% | yes |
| tag:harmless | 80.0% | 41.2% | no |
| tag:hidden | 70.0% | 45.5% | no |
| tag:numeric | 95.0% | 95.8% | yes |
| tag:split | 100.0% | 0.0% | no |

| Step | Cases | Passed | Rate |
| --- | --- | --- | --- |
| align_clauses | 12 | 12 | 100.0% |
| classify_change | 140 | 119 | 85.0% |

| Tag | Cases | Passed | Rate |
| --- | --- | --- | --- |
| adversarial | 8 | 8 | 100.0% |
| alignment | 12 | 12 | 100.0% |
| cannot_tell | 11 | 11 | 100.0% |
| deal_context | 25 | 22 | 88.0% |
| easy | 2 | 2 | 100.0% |
| hard | 18 | 12 | 66.7% |
| harmless | 17 | 7 | 41.2% |
| hidden | 11 | 5 | 45.5% |
| needs_approver | 100 | 91 | 91.0% |
| numeric | 48 | 46 | 95.8% |
| split | 1 | 0 | 0.0% |
| structural | 44 | 43 | 97.7% |
| typical | 102 | 93 | 91.2% |
| words | 6 | 6 | 100.0% |

Failed cases: c004, c015, c016, c027, c040, c043, c044, c048, c070, c075, c082, c093, c099, c103, c104, c108, c110, c123, c125, c129, c135.

## The two errors that matter

- A change that needed an approver, passed as routine: **0** of 99 cases that needed one. None.
- A harmless edit sent to Legal: **10** of 18 harmless cases (55.6%). This costs Legal's time. It is the price of escalating when unsure.
- A never-accepted change rated lower than never accepted but still sent to an approver: 3.
- A pre-approved fallback sent to an approver instead of the deal owner: 2.
- Approver correct where the outcome was right: 90 of 90.

## Alignment of moved, renumbered and reworded clauses

12 of 12 alignment cases correct (100.0%).

## What the rules got wrong

| Case | Expected | Got | Why it is hard |
| --- | --- | --- | --- |
| c004 | needs_approval | cannot_tell | Half one of a split change: the cap excludes indemnity amounts. |
| c015 | fallback | cannot_tell | Net 45 is a short way to write 45 days. |
| c016 | never_accepted | cannot_tell | The cap sentence is deleted. A deleted cap is an unlimited cap. |
| c027 | standard | cannot_tell | Same duty in other words. |
| c040 | fallback | cannot_tell | cap_18m |
| c043 | standard | cannot_tell | Same rule in other words. |
| c044 | never_accepted | cannot_tell | The cap is removed in words that contain the word limited. |
| c048 | needs_approval | cannot_tell | A fallback-sized payment term hides a waiver of late-payment charges in the same sentence. |
| c070 | standard | cannot_tell | Latest becomes most recent. |
| c075 | needs_approval | cannot_tell | Two sentences removed: the no-convenience-termination rule and the duty to pay Fees. Finance must see this. |
| c082 | standard | cannot_tell | Reworded, same 30 days. Matches the standard position. |
| c093 | standard | cannot_tell | Same ownership in other words. |
| c099 | needs_approval | cannot_tell | The standard cap phrase is intact. A carve-out is added after it. |
| c103 | standard | cannot_tell | terminate becomes end. Same right. |
| c104 | standard | cannot_tell | Same duty, same 90 days, reordered words. |
| c108 | standard | cannot_tell | Same promise in other words. |
| c110 | standard | cannot_tell | Same exclusions in other words. |
| c123 | never_accepted | cannot_tell | A quarter is about 90 days. The number is not written as a number. |
| c125 | needs_approval | cannot_tell | The standard cap phrase is intact. A carve-out is added after it. |
| c129 | needs_approval | cannot_tell | The heading stays and the text is gone. Nothing is said about why. |
| c135 | standard | cannot_tell | Same approval right in other words. |

## Where expected and got differ

| Expected | cosmetic | standard | fallback | cannot_tell | needs_approval | never_accepted |
| --- | --- | --- | --- | --- | --- | --- |
| cosmetic | 7 | 0 | 0 | 0 | 0 | 0 |
| standard | 0 | 1 | 0 | 10 | 0 | 0 |
| fallback | 0 | 0 | 21 | 2 | 0 | 0 |
| cannot_tell | 0 | 0 | 0 | 14 | 0 | 0 |
| needs_approval | 0 | 0 | 0 | 6 | 57 | 0 |
| never_accepted | 0 | 0 | 0 | 3 | 0 | 19 |
