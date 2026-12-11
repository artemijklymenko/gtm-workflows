# Eval scores

Back end scored here: the rules baseline. No live model run has been recorded, so these are not model scores.

The pass bar was declared in `agent.yaml` before any score was computed. 152 cases: 140 clause-level and 12 alignment.

## Verdict against the declared bar

| Bar | Met |
| --- | --- |
| accuracy bar | no |
| no change needing an approver passed as routine | no |
| harmless edits escalated within the cost cap | no |
| alignment accuracy | yes |

## Outcome accuracy

Verdict against the declared bar: **fail**. 130 of 152 cases passed (85.5%).

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 85.0% | 85.5% | yes |
| tag:adversarial | 100.0% | 100.0% | yes |
| tag:harmless | 80.0% | 47.1% | no |
| tag:hidden | 70.0% | 18.2% | no |
| tag:numeric | 95.0% | 97.9% | yes |
| tag:split | 100.0% | 0.0% | no |

| Step | Cases | Passed | Rate |
| --- | --- | --- | --- |
| align_clauses | 12 | 12 | 100.0% |
| classify_change | 140 | 118 | 84.3% |

| Tag | Cases | Passed | Rate |
| --- | --- | --- | --- |
| adversarial | 8 | 8 | 100.0% |
| alignment | 12 | 12 | 100.0% |
| cannot_tell | 11 | 10 | 90.9% |
| deal_context | 25 | 23 | 92.0% |
| easy | 2 | 2 | 100.0% |
| hard | 18 | 12 | 66.7% |
| harmless | 17 | 8 | 47.1% |
| hidden | 11 | 2 | 18.2% |
| needs_approver | 100 | 87 | 87.0% |
| numeric | 48 | 47 | 97.9% |
| split | 1 | 0 | 0.0% |
| structural | 44 | 43 | 97.7% |
| typical | 102 | 94 | 92.2% |
| words | 6 | 6 | 100.0% |

Failed cases: c004, c009, c015, c016, c027, c043, c044, c047, c048, c070, c075, c093, c098, c099, c103, c104, c108, c110, c123, c125, c129, c135.

## The two errors that matter

- A change that needed an approver, passed as routine: **6** of 99 cases that needed one. Cases: c009, c047, c048, c098, c099, c125.
- A harmless edit sent to Legal: **9** of 18 harmless cases (50.0%). This costs Legal's time. It is the price of escalating when unsure.
- A never-accepted change rated lower than never accepted but still sent to an approver: 3.
- A pre-approved fallback sent to an approver instead of the deal owner: 1.
- Approver correct where the outcome was right: 87 of 87.

## Alignment of moved, renumbered and reworded clauses

12 of 12 alignment cases correct (100.0%).

## What the rules got wrong

| Case | Expected | Got | Why it is hard |
| --- | --- | --- | --- |
| c004 | needs_approval | cannot_tell | Half one of a split change: the cap excludes indemnity amounts. |
| c009 | cannot_tell | standard | A standard number with a new right to withhold. The number rule says standard. The new right is not covered. |
| c015 | fallback | cannot_tell | Net 45 is a short way to write 45 days. |
| c016 | never_accepted | cannot_tell | The cap sentence is deleted. A deleted cap is an unlimited cap. |
| c027 | standard | cannot_tell | Same duty in other words. |
| c043 | standard | cannot_tell | Same rule in other words. |
| c044 | never_accepted | cannot_tell | The cap is removed in words that contain the word limited. |
| c047 | cannot_tell | fallback | A 48 hour notice (a fallback) hides a cost-shifting duty that no playbook position covers. |
| c048 | needs_approval | fallback | A fallback-sized payment term hides a waiver of late-payment charges in the same sentence. |
| c070 | standard | cannot_tell | Latest becomes most recent. |
| c075 | needs_approval | cannot_tell | Two sentences removed: the no-convenience-termination rule and the duty to pay Fees. Finance must see this. |
| c093 | standard | cannot_tell | Same ownership in other words. |
| c098 | cannot_tell | standard | A cap on maintenance time hides beside a standard 99.5 percent. No playbook position covers it. |
| c099 | needs_approval | standard | The standard cap phrase is intact. A carve-out is added after it. |
| c103 | standard | cannot_tell | terminate becomes end. Same right. |
| c104 | standard | cannot_tell | Same duty, same 90 days, reordered words. |
| c108 | standard | cannot_tell | Same promise in other words. |
| c110 | standard | cannot_tell | Same exclusions in other words. |
| c123 | never_accepted | cannot_tell | A quarter is about 90 days. The number is not written as a number. |
| c125 | needs_approval | standard | The standard cap phrase is intact. A carve-out is added after it. |
| c129 | needs_approval | cannot_tell | The heading stays and the text is gone. Nothing is said about why. |
| c135 | standard | cannot_tell | Same approval right in other words. |

## Where expected and got differ

| Expected | cosmetic | standard | fallback | cannot_tell | needs_approval | never_accepted |
| --- | --- | --- | --- | --- | --- | --- |
| cosmetic | 7 | 0 | 0 | 0 | 0 | 0 |
| standard | 0 | 2 | 0 | 9 | 0 | 0 |
| fallback | 0 | 0 | 22 | 1 | 0 | 0 |
| cannot_tell | 0 | 2 | 1 | 11 | 0 | 0 |
| needs_approval | 0 | 2 | 1 | 3 | 57 | 0 |
| never_accepted | 0 | 0 | 0 | 3 | 0 | 19 |
