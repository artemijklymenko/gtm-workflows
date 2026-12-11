# Scoring the next tool request

Use this before any new tool is bought. Seven questions, each scored 0 to 2, 14 points in all. The scorer is `stackaudit/rubric.py`. The three requests below are generated, not real.

| # | Question | Score |
|---|---|---|
| 1 | Does the stack already hold the capability? | 2 if no tool holds it, 1 if a tool holds it in part or does not use it, 0 if a tool in use already holds it in full |
| 2 | Is there a pilot on the company's own data before buying? | 2 yes, 1 planned, 0 no |
| 3 | Is the first term 12 months or shorter? | 2 for 12 months or less, 1 for up to 24, 0 for longer |
| 4 | Are the requirements written down? | 2 yes, 1 in part, 0 no |
| 5 | Has post-sale support been reference-checked? | 2 for two or more customer references, 1 for one, 0 for none |
| 6 | Does it have an open API and let data move freely? | 2 open, 1 limited, 0 none |
| 7 | Does every record it creates map back to the CRM? | 2 all, 1 some, 0 none |

## Outcomes

- Approve: 12 points or more and no zero on any question.
- Pilot first: 8 to 11 points, or 12 or more with a zero on a question that does not block.
- Decline: under 8 points, or a zero on a blocking question. Blocking questions: capability exists, crm mapping.

A request for something the stack already does is declined whatever else it scores. So is one whose records would not map back to the CRM.

## Three requests, scored

| Request | Annual cost EUR | capability exists | pilot | first term | requirements | support reference | open api | crm mapping | Total | Outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| Call summary add-on | 9,000 | 0 | 1 | 2 | 1 | 1 | 1 | 1 | 7 | decline |
| Partner portal | 14,000 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 14 | approve |
| Revenue forecasting add-on | 16,000 | 2 | 1 | 2 | 1 | 1 | 2 | 1 | 10 | pilot first |

- Call summary add-on: decline. Blocked: capability exists (Conversation recording already holds it).
- Partner portal: approve. Every criterion scores at least 1 and the total reaches the approval mark.
- Revenue forecasting add-on: pilot first. Total 10 is under the approval mark of 12.
