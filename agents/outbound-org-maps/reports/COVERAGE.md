# Coverage of the target list

The data is synthetic and the company invented. Nothing here is a real-world result.

> Built on the rules baseline. It missed its declared bar for title classification (see reports/EVALS.md), so the roles, gaps and plans here are not validated and a person checks them before use.

Committee found against the roles a deal of this size needs, for 60 target accounts as of 2026-11-30.

| Result | Accounts | Share |
| --- | --- | --- |
| Full committee found | 15 | 25% |
| Every role covered, one by a substitute | 8 | 13% |
| At least one role missing | 37 | 62% |

![Committee coverage by role](charts/coverage.png)

## The role most often missing

The role missing most often is technical evaluator: missing in 27 of 60 accounts that need it.

| Role | Accounts that need it | Found | Covered by a substitute | Missing |
| --- | --- | --- | --- | --- |
| Technical evaluator | 60 | 33 | 0 | 27 |
| Executive sponsor | 60 | 52 | 0 | 8 |
| Budget owner | 60 | 38 | 18 | 4 |
| Procurement or legal | 18 | 14 | 0 | 4 |
| Owns the problem | 60 | 59 | 0 | 1 |
| User | 18 | 18 | 0 | 0 |

## By segment

| Segment | Accounts | Full committee | Missing roles in total |
| --- | --- | --- | --- |
| FS_MM | 16 | 3 | 11 |
| HC_MM | 4 | 0 | 4 |
| LOG_ENT | 18 | 9 | 11 |
| LOG_MM | 18 | 2 | 16 |
| RET_MM | 4 | 1 | 2 |

## Single-threaded accounts

2 accounts have every contact in a purchase role in one function: A0437, A0504.

## Contacts removed before mapping

| Reason | Contacts |
| --- | --- |
| Left the company | 51 |
| Not verified in a year | 24 |
| Do not contact | 10 |
| Open conversation | 9 |
| Duplicate | 6 |
| Via the CSM | 6 |
| Quarantined (malformed rows in any input) | 9 |

![Contacts removed by reason](charts/removed.png)

## Plans

| Measure | Count |
| --- | --- |
| Accounts with a three-step entry plan | 38 |
| Accounts with fewer than three steps | 22 |
| Accounts with no plan | 0 |
| Touches routed through an assistant | 9 |
| Touches that depend on an inferred line | 35 |
| Planned touches in total | 162 |
| Signal touches planned | 5 |
| Signal touches held by a rate limit | 12 |

## Signals

| Outcome at load | Signals |
| --- | --- |
| accepted | 38 |
| held | 2 |
| ignored | 5 |
| quarantined | 3 |

| Outcome in the plan | Signals |
| --- | --- |
| held | 12 |
| merged into entry step 1 | 21 |
| planned | 5 |

## Model use in this run

The back end was the rules baseline: 559 step calls, 290 answered from the title cache, budget of 1200 calls.
