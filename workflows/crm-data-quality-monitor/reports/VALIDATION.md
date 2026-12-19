# Validation: found against planted

The generator planted the problems and wrote `answer/`. Validation is the only step that reads it. The monitor never does. Both sides come from one build, so this shows that the code finds what was put in. It does not measure real CRM quality.

## Field rules, per rule

Found means a finding with this rule and record was opened on or after the day the problem arrived. Days to detect: first-seen day minus arrival day. Findings not planted: other findings of the rule, mostly from the shared data itself (for example open deals whose close date had already passed) or from time passing.

| Rule | Planted | Found | Missed | Mean days to detect | Max days | Findings not planted |
|---|---|---|---|---|---|---|
| ACC-CITY-FORMAT | 14 | 14 | 0 | 0.0 | 0 | 0 |
| ACC-COUNTRY-VARIANT | 43 | 43 | 0 | 0.0 | 0 | 0 |
| ACC-CUSTOMER-NO-WON | 11 | 11 | 0 | 0.0 | 0 | 0 |
| ACC-INDUSTRY-VARIANT | 38 | 38 | 0 | 0.0 | 0 | 0 |
| ACC-NAME-FORMAT | 9 | 9 | 0 | 0.0 | 0 | 6 |
| ACC-OWNER-INACTIVE | 109 | 109 | 0 | 0.0 | 0 | 2 |
| ACC-PHONE-FORMAT | 9 | 9 | 0 | 0.0 | 0 | 0 |
| ACC-WON-NOT-CUSTOMER | 8 | 8 | 0 | 0.0 | 0 | 0 |
| CON-COUNTRY-VARIANT | 33 | 33 | 0 | 0.0 | 0 | 0 |
| CON-DNC-IN-SEQUENCE | 11 | 11 | 0 | 0.0 | 0 | 2 |
| CON-EMAIL-FORMAT | 45 | 45 | 0 | 0.0 | 0 | 21 |
| CON-EMAIL-MALFORMED | 23 | 23 | 0 | 0.0 | 0 | 0 |
| CON-NO-ACCOUNT | 20 | 20 | 0 | 0.0 | 0 | 0 |
| CON-PHONE-FORMAT | 18 | 18 | 0 | 0.0 | 0 | 0 |
| DEAL-AMOUNT-ABSURD | 7 | 7 | 0 | 0.0 | 0 | 0 |
| DEAL-AMOUNT-ZERO | 8 | 8 | 0 | 0.0 | 0 | 0 |
| DEAL-CLOSE-DATE-PAST | 17 | 17 | 0 | 0.0 | 0 | 8 |
| DEAL-NO-AMOUNT | 9 | 9 | 0 | 0.0 | 0 | 0 |
| DEAL-NO-CLOSE-DATE | 13 | 13 | 0 | 0.0 | 0 | 0 |
| DEAL-NO-DECISION-MAKER | 7 | 7 | 0 | 0.0 | 0 | 2 |
| DEAL-NO-NEXT-STEP | 16 | 16 | 0 | 0.0 | 0 | 0 |
| DEAL-OWNER-INACTIVE | 36 | 36 | 0 | 0.0 | 0 | 9 |
| DEAL-STALE | 12 | 12 | 0 | 0.0 | 0 | 20 |

Field-rule problems planted: 516. Found: 516. Missed: 0.

## Account duplicates

True duplicate account pairs in the key: 44. Thresholds: likely 0.8, possible 0.55. These were set in the design before the first run and not tuned.

| Tier (score at or above) | Pairs flagged | True | False | Precision | Recall |
|---|---|---|---|---|---|
| likely (0.8) | 21 | 21 | 0 | 100% | 48% |
| possible (0.55) | 79 | 42 | 37 | 53% | 95% |

![Precision and recall by threshold](charts/duplicate_precision_recall.png)

### By kind of duplicate

| Kind | Pairs | Likely | Possible only | Missed |
|---|---|---|---|---|
| little_in_common_domain_city_phone | 1 | 0 | 1 | 0 |
| little_in_common_domain_only | 1 | 0 | 0 | 1 |
| little_in_common_phone_city | 1 | 0 | 0 | 1 |
| same_domain | 7 | 3 | 4 | 0 |
| same_name_city | 7 | 0 | 7 | 0 |
| spacing | 7 | 5 | 2 | 0 |
| suffix | 11 | 8 | 3 | 0 |
| typo | 9 | 5 | 4 | 0 |

### The hard cases

| Pair | Kind | Score | Tier | Name | Domain | City | Country | Phone |
|---|---|---|---|---|---|---|---|---|
| A0124 and A0642 | little_in_common_domain_city_phone | 0.71 | possible | 0.52 | 1 | 1 | 1 | 0 |
| A0164 and A0643 | little_in_common_domain_only | 0.51 | missed | 0.39 | 1 | 0 | 1 | 0 |
| A0428 and A0644 | little_in_common_phone_city | 0.45 | missed | 0.26 | 0 | 1 | 1 | 1 |

These are real duplicates with few signals in common. A pair that scores below the possible line is missed, and it is shown here as missed.

### Lookalike companies that must not merge

| Pair | Names | Countries | Name-only matcher | Scored matcher | Score |
|---|---|---|---|---|---|
| A0236 and A0645 | Maplecross Technical Services / Maplecross Technical Services ApS | Germany / Denmark | would merge | none | 0.40 |
| A0592 and A0646 | Linden Maintenance / Linden Maintenance | France / Austria | would merge | none | 0.40 |
| A0597 and A0647 | Pendle Bridge Logistics / Pendle Bridge Logistics S.p.A. | Germany / Italy | would merge | none | 0.40 |

A name-only matcher at 0.9 similarity flags 73 account pairs on the last day. 34 are true duplicates and 39 are different companies, including the lookalikes above. The scored matcher proposes none of the lookalikes.

### False alarms and misses

At the likely tier there are 0 false pairs. At the possible tier there are 37. Most are companies in the shared data that share a first word and a country, such as two firms named alike in one country. They sit just above the possible line, between 0.55 and 0.62.

## Contact duplicates

| Tier (score at or above) | Pairs flagged | True | False | Precision | Recall |
|---|---|---|---|---|---|
| likely (0.8) | 21 | 21 | 0 | 100% | 50% |
| possible (0.5) | 28 | 28 | 0 | 100% | 67% |

| Kind | Pairs | Likely | Possible only | Missed |
|---|---|---|---|---|
| email_case | 21 | 21 | 0 | 0 |
| two_emails | 21 | 0 | 7 | 14 |

The same person with two different email addresses is found only when the phone number also matches.

## What each similarity signal adds

Each row drops one signal and rescales the other weights to sum to one, with the same thresholds.

| Variant | Likely true | Likely false | Possible true | Possible false | Possible precision | Possible recall |
|---|---|---|---|---|---|---|
| all five signals | 21 | 0 | 42 | 37 | 53% | 95% |
| without name | 26 | 0 | 36 | 0 | 100% | 82% |
| without domain | 34 | 5 | 43 | 508 | 8% | 98% |
| without city | 19 | 0 | 43 | 4 | 91% | 98% |
| without country | 20 | 0 | 42 | 7 | 86% | 95% |
| without phone | 24 | 0 | 43 | 215 | 17% | 98% |

The possible tier on its own: without it, recall on account pairs is 48% instead of 95%, and the review list shrinks from 79 pairs to 21.

## Merge checks

31 merges were applied, each from an approved row. Blocked: 0. After every merge the check found no orphaned contact, deal or enrolment and no lost do-not-contact flag.
