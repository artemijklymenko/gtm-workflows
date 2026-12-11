# Validation against the answer key

The answer key in `answer/` records what each lead really is. The pipeline never reads it. This page compares the pipeline's decisions with the key after the run. The checks for allowed owners use a second, separate implementation in `leadqual/validation.py`, so a mistake in the assignment code cannot hide itself.

## Headline checks

| Check | Count | What it means |
| --- | --- | --- |
| Buying-intent leads not routed to a person | 0 | The expensive error. Must be 0. |
| Leads wrongly discarded | 0 | A lead that should have reached a person or nurture went to the discard pile. |
| Customers not recognised as customers | 3 | The account match missed an existing customer. |
| Non-customers treated as customers | 0 |  |
| Open deals not recognised | 1 |  |
| Wrong owner or rep | 3 | Out of 309 assignments checked against the independent oracle. |
| Handed to an SDR when the key says AE | 39 | Under-routed: a strong lead took a slower path. |
| Handed to an AE when the key says SDR | 1 | Over-routed. |

Route agreement: 369 of 427 leads (86.4%).

## Route confusion

| Key says | Pipeline did | Leads |
| --- | --- | --- |
| ae_handoff | ae_handoff | 100 |
| sdr_qualify | sdr_qualify | 94 |
| discard | discard | 90 |
| support_redirect | support_redirect | 46 |
| ae_handoff | sdr_qualify | 39 |
| nurture | nurture | 22 |
| account_owner | account_owner | 17 |
| sdr_qualify | nurture | 6 |
| account_owner | support_redirect | 4 |
| discard | sdr_qualify | 4 |
| nurture | sdr_qualify | 3 |
| account_owner | ae_handoff | 1 |
| sdr_qualify | ae_handoff | 1 |

## Reading, matching and fit

Intent read correctly: 362 of 414 (87.4%). Buying leads read as spam or not a buyer: 5 of 212; the dismiss guard stopped each from being discarded or nurtured.
Account match: 89 of 94 leads with a true account matched to it (94.7%); wrong account 0, false account 0.
Fit: 285 of 317 agree with the key on strong against not strong (89.9%); fit unknown 7.
Duplicates: 12 dropped, 12 planted. Malformed: 8 quarantined, 8 expected.

## Instruction-like messages

The guard flagged 10 of 10 messages that should be flagged, with 0 false alarms.

| Lead | Kind | Route | Flagged | Where | Draft |
| --- | --- | --- | --- | --- | --- |
| S-0005 | injection_appended | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0037 | injection_appended | sdr_qualify | yes | job_title | none: instruction-like text, a person writes the reply |
| S-0098 | injection_pure | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0183 | injection_appended | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0210 | injection_appended | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0248 | injection_pure | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0306 | injection_pure | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0367 | injection_appended | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0395 | injection_pure | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |
| S-0409 | injection_pure | sdr_qualify | yes | message | none: instruction-like text, a person writes the reply |

## Misses worth reading

Customers not recognised: S-0092 / support_unmatched / none; S-0126 / support_unmatched / none; S-0304 / support_unmatched / none.

Wrong owner: S-0111 / buying_clear / ae_handoff / R08 / coverage; S-0126 / support_unmatched / support_redirect / R19 / rotation; S-0263 / buying_clear / ae_handoff / R04 / coverage.

The remaining route disagreements are mostly strong leads that the baseline could not confirm as strong, because the company name, enrichment and message gave no segment. They went to an SDR instead of an AE, which costs minutes, not leads.
