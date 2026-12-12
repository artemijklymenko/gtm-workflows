# Redline patterns across the 36 returned contracts

133 substantive changes in 36 contracts. All data is synthetic and the company is invented. Nothing here is a real-world result. Built from the rules baseline run.

## Which clauses customers change most

| Clause | Changes | Contracts | Share of contracts | Accepted without an approver | Sent to an approver |
| --- | --- | --- | --- | --- | --- |
| Fees and Payment | 20 | 19 | 53% | 3 | 17 |
| Limitation of Liability | 17 | 16 | 44% | 0 | 17 |
| Service Levels | 12 | 12 | 33% | 3 | 9 |
| Governing Law and Jurisdiction | 10 | 5 | 14% | 2 | 8 |
| Data Protection | 9 | 9 | 25% | 5 | 4 |
| Audit Rights | 8 | 8 | 22% | 1 | 7 |
| Term and Renewal | 8 | 8 | 22% | 1 | 7 |
| Changes to the Service | 6 | 6 | 17% | 2 | 4 |
| Indemnities | 6 | 6 | 17% | 0 | 6 |
| Insurance | 5 | 5 | 14% | 0 | 5 |
| Security | 5 | 5 | 14% | 2 | 3 |
| Assignment | 4 | 4 | 11% | 2 | 2 |
| Intellectual Property | 4 | 4 | 11% | 0 | 4 |
| Notices | 4 | 4 | 11% | 2 | 2 |
| Confidentiality | 3 | 3 | 8% | 1 | 2 |
| Publicity | 3 | 3 | 8% | 1 | 2 |
| Subcontractors | 3 | 3 | 8% | 2 | 1 |
| Termination | 2 | 2 | 6% | 0 | 2 |
| Exclusivity (new clause) | 1 | 1 | 3% | 0 | 1 |
| Most Favoured Pricing (new clause) | 1 | 1 | 3% | 0 | 1 |
| Review Notes (new clause) | 1 | 1 | 3% | 0 | 1 |
| Source Code Escrow (new clause) | 1 | 1 | 3% | 0 | 1 |

## Which changes are most often accepted without an approver

Share of a clause's changes that were routine or had a pre-approved fallback. A clause with many changes and a high share is already working.

| Clause | Changes | Routine or fallback | Share |
| --- | --- | --- | --- |
| Subcontractors | 3 | 2 | 67% |
| Data Protection | 9 | 5 | 56% |
| Assignment | 4 | 2 | 50% |
| Notices | 4 | 2 | 50% |
| Security | 5 | 2 | 40% |
| Changes to the Service | 6 | 2 | 33% |
| Confidentiality | 3 | 1 | 33% |
| Publicity | 3 | 1 | 33% |

## Which fallback to pre-approve next

Positions that needed an approver, ranked by how many contracts asked for them and the deal value behind them. A position that many customers ask for and that Legal would accept is the next fallback to write.

| Position | What it is | Approver | Contracts | Deal value behind it (EUR) |
| --- | --- | --- | --- | --- |
| late_interest_removed | Interest on late payment removed or waived. | Finance | 4 | 219,352 |
| pay_net_60 | Payment within 46 to 60 days. | Finance | 4 | 84,091 |
| auto_renewal_removed | Automatic renewal removed or made subject to the customer's agreement. | Finance | 4 | 59,177 |
| indemnity_cap_removed | An indemnity that sits outside the liability cap. | Legal | 3 | 128,491 |
| cap_2x | Cap above 1.5 and up to 2 times the annual Fees. | Legal | 3 | 64,894 |
| cap_carve_out | Amounts or claims excluded from the cap, or counted outside it. | Legal | 3 | 55,560 |
| law_other | Any other governing law or courts. | Legal | 2 | 387,878 |
| law_customer_eu | The law and courts of the customer's own country, where that country is listed in eu_governing_law. | Deal owner | 2 | 154,726 |

## Gaps in the playbook

Changes the baseline could not place. Each is a place where the playbook is silent or the rules are blind.

| Clause | Changes not placed |
| --- | --- |
| Limitation of Liability | 5 |
| Fees and Payment | 2 |
| Indemnities | 2 |
| Changes to the Service | 1 |
| Confidentiality | 1 |
| Data Protection | 1 |
| Intellectual Property | 1 |
| Notices | 1 |

## Cosmetic edits set aside

| Kind | Count |
| --- | --- |
| defined term rename | 14 |
| moved clause | 19 |
| moved sentence | 1 |
| number style | 14 |
| renumbering | 22 |
| spelling | 15 |
| typo | 21 |

## How many changes the rules settle alone

53 of 133 changes carry a number that a numeric rule can read. In 53 of them the numeric rule and the final outcome agree, so the model step added nothing. The model earns its place on the other changes, where the answer depends on words and not on a number.
