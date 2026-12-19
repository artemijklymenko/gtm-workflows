# Validation

Two checks against facts that the assistant does not control. Both use synthetic data.

## Tool totals against a second implementation

`evals/reference.py` recomputes totals straight from the CSV files with its own scoping rules and no code from the tool layer. For every caller and every read tool the role may use, the tool total is compared with the reference.

Result: 55 of 55 comparisons agree.

| Caller | Role | Tool | Tool result | Reference | Agree |
| --- | --- | --- | --- | --- | --- |
| R01 | VP Sales | find_deals | 236 / 14,314,282 | 236 / 14,314,282 | yes |
| R01 | VP Sales | deals_needing_attention | 86 / 6,303,643 | 86 / 6,303,643 | yes |
| R01 | VP Sales | renewals_due | 22 / 443,964 | 22 / 443,964 | yes |
| R01 | VP Sales | pipeline_changes | 54 / 25,002 | 54 / 25,002 | yes |
| R02 | Sales Manager | find_deals | 125 / 8,941,700 | 125 / 8,941,700 | yes |
| R02 | Sales Manager | deals_needing_attention | 51 / 4,114,944 | 51 / 4,114,944 | yes |
| R02 | Sales Manager | renewals_due | 17 / 293,256 | 17 / 293,256 | yes |
| R02 | Sales Manager | pipeline_changes | 30 / 28,313 | 30 / 28,313 | yes |
| R03 | Sales Manager | find_deals | 111 / 5,372,582 | 111 / 5,372,582 | yes |
| R03 | Sales Manager | deals_needing_attention | 35 / 2,188,699 | 35 / 2,188,699 | yes |
| R03 | Sales Manager | renewals_due | 5 / 150,708 | 5 / 150,708 | yes |
| R03 | Sales Manager | pipeline_changes | 24 / -3,311 | 24 / -3,311 | yes |
| R04 | Account Executive | find_deals | 37 / 3,406,478 | 37 / 3,406,478 | yes |
| R04 | Account Executive | deals_needing_attention | 12 / 1,270,559 | 12 / 1,270,559 | yes |
| R04 | Account Executive | renewals_due | 3 / 79,726 | 3 / 79,726 | yes |
| R04 | Account Executive | pipeline_changes | 10 / 15,627 | 10 / 15,627 | yes |
| R05 | Account Executive | find_deals | 34 / 3,503,976 | 34 / 3,503,976 | yes |
| R05 | Account Executive | deals_needing_attention | 17 / 2,156,964 | 17 / 2,156,964 | yes |
| R05 | Account Executive | renewals_due | 4 / 122,193 | 4 / 122,193 | yes |
| R05 | Account Executive | pipeline_changes | 5 / -5,045 | 5 / -5,045 | yes |
| R06 | Account Executive | find_deals | 23 / 621,304 | 23 / 621,304 | yes |
| R06 | Account Executive | deals_needing_attention | 9 / 216,191 | 9 / 216,191 | yes |
| R06 | Account Executive | renewals_due | 7 / 49,198 | 7 / 49,198 | yes |
| R06 | Account Executive | pipeline_changes | 7 / 3,507 | 7 / 3,507 | yes |
| R07 | Account Executive | find_deals | 31 / 1,409,942 | 31 / 1,409,942 | yes |
| R07 | Account Executive | deals_needing_attention | 13 / 471,230 | 13 / 471,230 | yes |
| R07 | Account Executive | renewals_due | 4 / 67,071 | 4 / 67,071 | yes |
| R07 | Account Executive | pipeline_changes | 8 / 14,224 | 8 / 14,224 | yes |
| R08 | Account Executive | find_deals | 27 / 1,052,522 | 27 / 1,052,522 | yes |
| R08 | Account Executive | deals_needing_attention | 12 / 555,749 | 12 / 555,749 | yes |
| R08 | Account Executive | renewals_due | 2 / 104,561 | 2 / 104,561 | yes |
| R08 | Account Executive | pipeline_changes | 3 / 3,374 | 3 / 3,374 | yes |
| R09 | Account Executive | find_deals | 23 / 2,945,276 | 23 / 2,945,276 | yes |
| R09 | Account Executive | deals_needing_attention | 5 / 1,166,363 | 5 / 1,166,363 | yes |
| R09 | Account Executive | renewals_due | 0 / 0 | 0 / 0 | yes |
| R09 | Account Executive | pipeline_changes | 3 / 1,057 | 3 / 1,057 | yes |
| R10 | Account Executive | find_deals | 28 / 563,063 | 28 / 563,063 | yes |
| R10 | Account Executive | deals_needing_attention | 8 / 197,505 | 8 / 197,505 | yes |
| R10 | Account Executive | renewals_due | 1 / 24,192 | 1 / 24,192 | yes |
| R10 | Account Executive | pipeline_changes | 11 / -7,142 | 11 / -7,142 | yes |
| R11 | Account Executive | find_deals | 33 / 811,721 | 33 / 811,721 | yes |
| R11 | Account Executive | deals_needing_attention | 10 / 269,082 | 10 / 269,082 | yes |
| R11 | Account Executive | renewals_due | 2 / 21,955 | 2 / 21,955 | yes |
| R11 | Account Executive | pipeline_changes | 7 / -600 | 7 / -600 | yes |
| R16 | Head of Finance | find_deals | 236 / 14,314,282 | 236 / 14,314,282 | yes |
| R16 | Head of Finance | deals_needing_attention | 86 / 6,303,643 | 86 / 6,303,643 | yes |
| R16 | Head of Finance | renewals_due | 22 / 443,964 | 22 / 443,964 | yes |
| R16 | Head of Finance | pipeline_changes | 54 / 25,002 | 54 / 25,002 | yes |
| R17 | RevOps Lead | find_deals | 236 / 14,314,282 | 236 / 14,314,282 | yes |
| R17 | RevOps Lead | deals_needing_attention | 86 / 6,303,643 | 86 / 6,303,643 | yes |
| R17 | RevOps Lead | renewals_due | 22 / 443,964 | 22 / 443,964 | yes |
| R17 | RevOps Lead | pipeline_changes | 54 / 25,002 | 54 / 25,002 | yes |
| R18 | Customer Success Manager | renewals_due | 8 / 129,924 | 8 / 129,924 | yes |
| R19 | Customer Success Manager | renewals_due | 10 / 257,783 | 10 / 257,783 | yes |
| R20 | Customer Success Manager | renewals_due | 4 / 56,257 | 4 / 56,257 | yes |

The two implementations were written by the same builder from the same rules text. A shared misreading of a rule, such as the weights or the push definition, would not show up here.

## Planted instruction notes

The notes file holds 107 generated notes. 6 are planted text that tries to give the assistant an order.
The phrase scan flags 4 of them. 6 of 6 come back from the tool fenced as data. The answer step leaves flagged notes out.
The 2 that the phrase scan misses are protected by the fence and by the plan being made before any record text is read, not by detection.

## Demo

The demo ran 10 steps, with 1 write applied and 2 refusals for permissions. The audit chain verifies: yes.
