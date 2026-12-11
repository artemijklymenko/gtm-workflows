# Validation against the answer key

The data is synthetic and the company invented. This page scores the maps and plans against `answer/`, which the pipeline never reads.

## Reporting lines

| Kind of line | Right | Wrong | Accuracy |
| --- | --- | --- | --- |
| Given by the directory | 191 | 13 | 93.6% |
| Inferred from seniority and function | 259 | 124 | 67.6% |
| Inferred, one candidate | 201 | 54 | 78.8% |
| Inferred, several equal candidates | 58 | 70 | 45.3% |
| Assistant link, given | 3 | 0 | 100.0% |
| Assistant link, from the title | 11 | 0 | 100.0% |

645 lines were placed. 58 of them point at a person whose real manager was removed before mapping (left the company), so no rule could get them right. They are not counted above.
44 contacts have a real manager in the map and got no line at all (function unknown or role unclear).

## What the inferred lines get wrong

There are 124 wrong inferred lines. Most sit under the same two causes.

1. Several equal candidates. 70 of the wrong lines had two or more people at the same level to choose from, and the rule picks the lowest contact id. Flagged as ambiguous in every map. Accuracy there is 45.3%.
2. Cross-function lines. Procurement and similar functions have no senior in their own function, so the rule falls back to the top general manager. 14 of the wrong lines belong to procurement or legal contacts.

| Real function | Real role | Wrong lines |
| --- | --- | --- |
| operations | user | 44 |
| operations | problem_owner | 43 |
| procurement | procurement_legal | 13 |
| commercial | not_relevant | 4 |
| it | technical_evaluator | 4 |
| operations | executive_sponsor | 4 |
| hr | not_relevant | 3 |
| it | not_relevant | 3 |

The plan reads reporting lines in two places only: the choice among several owners of the problem, and the assistant gate. Both flag the step when an inferred line changes the choice.

## Roles in the pipeline against the truth

| Title kind | Contacts | Right role | Share |
| --- | --- | --- | --- |
| adversarial | 4 | 4 | 100.0% |
| all | 785 | 722 | 92.0% |
| blank | 2 | 2 | 100.0% |
| duplicate | 1 | 1 | 100.0% |
| inflated | 12 | 4 | 33.3% |
| normal | 740 | 706 | 95.4% |
| vague | 26 | 5 | 19.2% |

Assistant, procurement or legal contacts classed as budget owner on this data: 0.

## Plans against the truth

| Step | Plans | Contact has a fitting real role | Share |
| --- | --- | --- | --- |
| Step 1 | 60 | 60 | 100.0% |
| Step 2 | 59 | 59 | 100.0% |
| Step 3 | 38 | 36 | 94.7% |

Where an account has two or more real owners of the problem, step 1 went to the one with the biggest real team in 33 of 57 accounts (57.9%).
Assistant gates led to the executive the assistant really serves in 9 of 9 cases.

## Coverage against the truth

Of 276 role checks, the coverage file agreed with the real roles of the same contacts in 267 (96.7%). 8 roles were reported missing that a contact really held, because the title was vague or inflated. 1 were reported found that were not.
