# Validation against the answer key

All data here is synthetic and the company is invented. Nothing here is a real-world result. The answer key records what was planted. The pipeline never reads it. This page does.

## Intake

- Planted malformed rows: 15. Rejected with the planted reason: 15. Rejected with another reason: 0. Missed: 0. Good rows rejected: 0.
- Internal staff planted: 21. Dropped correctly: 21. Dropped wrongly: 0.
- Duplicates: 43 pairs of rows belong to one person. 43 were merged. 6 pairs of rows from different people were merged wrongly (two people with one name and one company, only one of whom attended).

## Matching

- 875 people. 384 were attached to an account, 156 went to the review queue and 335 had a business domain with no account.
- Attached correctly: 382 of 384 (99.5%).
- By method: domain 344 of 344, domain then name 12 of 12, name only 26 of 28 (92.9%).
- Of the 398 people who really belong to an account and used a business address, 382 were attached to it (96.0%).
- The review queue showed a best guess for 34 people. The guess was the right account for 29 (85.3%).
- 10 people who really sit on an open deal were held in the review queue instead of reaching the AE. That is the cost of never attaching a weak match.

Wrong attachments:

| Person | Method | Attached to | Real account |
|---|---|---|---|
| product-launch / mika.a@bellwethertransport-co.example | name | A0496 | A0430 |
| product-launch / nina.o@dunmorepointinstallations-co.example | name | A0437 | A0554 |

## Enrichment

- Lookups made: 335, one for each business-domain registrant with no account. Lookups avoided because the account was already known: 384.
- A build that looked up every business-domain registrant would make 719 lookups. Not enriching known accounts avoids 53.4% of them.
- 77 registrants stayed unknown because the stand-in table had no row, or no industry, or no employee count. They are in the review queue with the gap named.

## Classification

- 180 of 875 people stayed unknown and wait for a person. 97 of them attended, 94 were engaged (score 35 or more) and 20 asked a question. The review queue has no owner, no task and no clock in this build, so none of them gets a follow-up until a person works the queue.
- 695 people got a category and 695 of them were right (100.0%). The rules and the generator use the same definitions (open deal, customer, target, size band, competitor code, student keyword), so this figure checks for coding slips. It is not a measure of accuracy on real registrants.
- Competitors: 39 of 43 found. False competitor flags: 0.
- Question topic by keyword: 91 of 103 right.

Real category (rows) against the category assigned (columns):

| Real \ assigned | Open deal | Customer | Target account | New company in profile | Outside profile | Competitor | Student or job seeker | Unknown |
|---|---|---|---|---|---|---|---|---|
| Contact on an open deal | 100 | 0 | 0 | 0 | 0 | 0 | 0 | 10 |
| Customer | 0 | 91 | 0 | 0 | 0 | 0 | 0 | 8 |
| Target account | 0 | 0 | 193 | 0 | 0 | 0 | 0 | 20 |
| New company in profile | 0 | 0 | 0 | 136 | 0 | 0 | 0 | 48 |
| Outside profile | 0 | 0 | 0 | 0 | 83 | 0 | 0 | 29 |
| Competitor | 0 | 0 | 0 | 0 | 0 | 39 | 0 | 4 |
| Student or job seeker | 0 | 0 | 0 | 0 | 0 | 0 | 53 | 0 |
| Unknown, held for a person | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 61 |

## Suppression

- Do-not-contact: 17 of 17 applied.
- Open escalation: 15 of 15 applied.
- Recent touch by the same team: 10 of 11 applied. 1 of the others got only a nurture track, which the touching team does not own, so nothing changed.
- Recent touch by marketing for a person whose follow-up is a sales task, planted so that the task still goes out: 6 of 6 kept the task. 2 lost only the nurture track, as designed.
- Recent touch older than the window, planted not to suppress: 0 of 13 suppressed.
- People with nothing planted who were suppressed: 0 of 813.

