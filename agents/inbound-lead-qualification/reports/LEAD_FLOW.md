# Lead flow

Every number on this page comes from the run on the synthetic leads (as of 2026-11-30). The model steps ran as the rules baseline.

## What came in

| Item | Count |
| --- | --- |
| Submission lines read | 449 |
| Duplicates dropped (the same form sent again) | 12 |
| Quarantined (malformed) | 8 |
| Leads processed | 429 |
| Of those, repeat contacts linked to an earlier lead | 10 |

## Routes

| Route | Leads | Share |
| --- | --- | --- |
| ae_handoff | 102 | 23.8% |
| sdr_qualify | 142 | 33.1% |
| account_owner | 17 | 4.0% |
| support_redirect | 50 | 11.7% |
| nurture | 28 | 6.5% |
| discard | 90 | 21.0% |

311 leads went to a person and 28 to nurture. 90 were discarded, each with a reason, and the daily digest in `out/discard_digest.md` lists them.

![Where leads went](charts/where_leads_went.png)

## Response time against target

The clock runs in working minutes (09:00 to 17:30, Monday to Friday, two company holidays). Rep approval delay is a stated assumption: log-normal, median 7 working minutes. A lead that arrives out of hours starts its clock when the rep next opens, and is shown in its own rows.

| Group (target) | Out of hours | Leads | Median min | 90th pct min | Within target | Share |
| --- | --- | --- | --- | --- | --- | --- |
| account_owner (30 min) | no | 10 | 4.6 | 11.8 | 10 | 100.0% |
| account_owner (30 min) | yes | 7 | 16.1 | 66.8 | 5 | 71.4% |
| ae_handoff (15 min) | no | 68 | 7.1 | 21.8 | 53 | 77.9% |
| ae_handoff (15 min) | yes | 29 | 5.4 | 20.4 | 25 | 86.2% |
| sdr_qualify, buying (60 min) | no | 53 | 7.7 | 20.3 | 53 | 100.0% |
| sdr_qualify, buying (60 min) | yes | 12 | 8.0 | 20.6 | 12 | 100.0% |
| sdr_qualify, other (240 min) | no | 40 | 5.3 | 17.1 | 40 | 100.0% |
| sdr_qualify, other (240 min) | yes | 13 | 5.9 | 42.5 | 13 | 100.0% |
| support_redirect (120 min) | no | 41 | 7.8 | 29.4 | 41 | 100.0% |
| support_redirect (120 min) | yes | 9 | 7.9 | 12.3 | 9 | 100.0% |

In hours, 197 of 212 leads (92.9%) had a rep decision inside the target. This is a property of the simulation: the rep delay is drawn from the assumed distribution above and no rep behaviour was measured. Out of hours, 64 of 70 (91.4%).
The approval-ready draft is ready 18 seconds after the form (282 drafts, longest 18 seconds). These are the configured step times added up (an assumption in `config.yaml`, not a measured latency), so every draft has the same figure. What varies is the simulated rep delay.

![Time to first touch against target](charts/time_to_reply.png)

## Why leads were discarded

| Reason | Leads |
| --- | --- |
| not_a_buyer intent, unknown fit | 64 |
| spam intent, unknown fit | 26 |

## Data gaps

179 of 429 leads (41.7%) were handled with no gap in the data other than a personal email address, which has nothing to enrich. 162 had no gap at all.

| Gap | Leads |
| --- | --- |
| enrichment_not_applicable | 138 |
| fit_workers_unknown | 100 |
| fit_vertical_unknown | 91 |
| enrichment_not_found | 90 |
| fit_workers_message | 61 |
| fit_workers_form | 46 |
| company_blank | 28 |
| fit_vertical_message | 25 |
| enrichment_missing_employees | 11 |
| enrichment_down | 10 |
| enrichment_missing_field_workers | 8 |
| enrichment_missing_vertical | 7 |
| no_message | 3 |
| band_invalid | 1 |

## Fair rotation

Leads that went to a person, counted once per lead and rep (repeat contacts follow the first lead and are not counted again).

| Rep | Leads | By route |
| --- | --- | --- |
| R04 | 14 | account_owner 2, ae_handoff 12 |
| R05 | 14 | account_owner 4, ae_handoff 10 |
| R06 | 15 | account_owner 1, ae_handoff 14 |
| R07 | 15 | account_owner 4, ae_handoff 11 |
| R08 | 17 | account_owner 3, ae_handoff 14 |
| R09 | 9 | ae_handoff 9 |
| R10 | 13 | ae_handoff 13 |
| R11 | 11 | account_owner 3, ae_handoff 8 |
| R12 | 40 | sdr_qualify 40 |
| R13 | 38 | sdr_qualify 38 |
| R14 | 16 | sdr_qualify 16 |
| R15 | 32 | sdr_qualify 32 |
| R18 | 19 | support_redirect 19 |
| R19 | 17 | support_redirect 17 |
| R20 | 14 | support_redirect 14 |
| R21 | 11 | sdr_qualify 11 |
| R22 | 6 | ae_handoff 6 |

How a lead found its rep: coverage 83, coverage_fallback 1, none 118, owner 76, rotation 142, sticky 9.

## Approval gate

Of the drafts shown to a rep, the simulated decisions were: approved 230, edited 34, no draft 147, rejected 18. Nothing is sent without one of the approved or edited outcomes.

Six scenarios on a queue of their own, with real drafts from this run:

| Scenario | Result | Detail |
| --- | --- | --- |
| approved, then sent | executed | sent exactly as drafted |
| rejected, never sent | rejected | cannot execute P-0002: it is rejected, not approved |
| edited by the rep, then sent | executed | the edited text was sent: true |
| changed after approval, refused | refused | cannot execute P-0004: the file changed after approval (fingerprint mismatch) |
| approved by the agent itself, refused | refused | cannot approve P-0005: leadqual-agent proposed it and the policy forbids self approval |
| approved after 7 days, refused | refused | cannot approve P-0006: it is expired, not pending |

The audit chain for the demo has 15 entries and verifies: yes.

## The step to cut

Enrichment lookups for leads that already match a CRM account. With them, the run made 291 lookups. Without them, 219: 72 fewer. Over the 429 leads, 0 routes changed and 0 fit readings changed. The step can be cut: the CRM already holds the segment and size for a matched account.

