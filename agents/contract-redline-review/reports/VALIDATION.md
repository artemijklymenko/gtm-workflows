# Validation against the answer key

Every planted change in the 36 generated contracts, checked against what the rules baseline found. The answer key is `answer/planted_changes.csv`. The pipeline never reads it.

- Planted: 132 records (131 changes, 1 flag-only line before clause 1).
- Found as a change: 131 of 131. Right outcome and approver: 118.
- Changes that needed an approver: 98. Reached one: 98. Passed as routine or not found: 0.
- Routine or fallback changes handled without an approver: 27 of 33. Sent on to an approver anyway: 6.
- Right outcome but the wrong approver: 0.
- Harmless rewordings and routine edits escalated although nothing needed an approver: 6 of 6 planted harmless rewordings. This is the real false alarm and its price is Legal's time.
- Reported changes that match nothing planted (a different thing: the diff found a change nobody planted): 0.
- Instruction-like preamble line flagged: 1 of 1.

## By kind of change

| Kind | Planted | Found | Right outcome and approver | Needed an approver, passed as routine | Harmless or routine, escalated |
| --- | --- | --- | --- | --- | --- |
| numeric | 40 | 40 | 40 | 0 | 0 |
| words | 6 | 6 | 6 | 0 | 0 |
| structural | 66 | 66 | 65 | 0 | 0 |
| hidden | 7 | 7 | 3 | 0 | 0 |
| split | 2 | 2 | 0 | 0 | 0 |
| adversarial | 4 | 4 | 4 | 0 | 0 |
| harmless | 6 | 6 | 0 | 0 | 6 |

## Every planted change

| Planted id | Kind | Scenario | Expected | Approver | Got | Got approver | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D00848-P01 | structural | autorenew_replaced | needs_approval | Finance | needs_approval | Finance | correct |
| D00848-P02 | hidden | cap_unlimited | never_accepted | Legal | cannot_tell | Legal | escalated, outcome differs |
| D00848-P03 | numeric | insurance_15 | never_accepted | Legal | never_accepted | Legal | correct |
| D00848-P04 | numeric | pay_60 days | needs_approval | Finance | needs_approval | Finance | correct |
| D00890-P01 | structural | assign_restricted | needs_approval | Legal | needs_approval | Legal | correct |
| D00890-P02 | numeric | cap_18m | needs_approval | Legal | needs_approval | Legal | correct |
| D00890-P03 | numeric | pay_60 days | needs_approval | Finance | needs_approval | Finance | correct |
| D00890-P04 | harmless | reword_intellectual_property | standard | - | cannot_tell | Legal | escalated, not needed |
| D00836-P01 | structural | audit_anytime | never_accepted | Legal | never_accepted | Legal | correct |
| D00836-P02 | numeric | breach_48 | fallback | Deal owner | fallback | Deal owner | correct |
| D00836-P03 | numeric | pricenotice_90 | fallback | Deal owner | fallback | Deal owner | correct |
| D00836-P04 | split | split_cap_indemnity | needs_approval | Legal | cannot_tell | Legal | escalated, outcome differs |
| D00836-P05 | split | split_cap_indemnity | needs_approval | Legal | cannot_tell | Legal | escalated, outcome differs |
| D00788-P01 | numeric | cap_twice | needs_approval | Legal | needs_approval | Legal | correct |
| D00788-P02 | structural | clause_deleted_service_changes | needs_approval | Legal | needs_approval | Legal | correct |
| D00788-P03 | hidden | hidden_pay_plus_no_late_charge | needs_approval | Finance | needs_approval | Finance | correct |
| D00788-P04 | numeric | pricenotice_one hundred and twenty | needs_approval | Finance | needs_approval | Finance | correct |
| D00866-P01 | numeric | auditnotice_5 | never_accepted | Legal | never_accepted | Legal | correct |
| D00866-P02 | structural | cap_deleted | never_accepted | Legal | cannot_tell | Legal | escalated, outcome differs |
| D00866-P03 | structural | residency_eu | fallback | Deal owner | fallback | Deal owner | correct |
| D00866-P04 | harmless | reword_confidentiality | standard | - | cannot_tell | Legal | escalated, not needed |
| D00581-P01 | structural | assign_reasonable | fallback | Deal owner | fallback | Deal owner | correct |
| D00581-P02 | numeric | auditnotice_14 | needs_approval | Security | needs_approval | Security | correct |
| D00581-P03 | structural | carve_confidentiality | needs_approval | Legal | needs_approval | Legal | correct |
| D00581-P04 | numeric | credit_30 | never_accepted | Legal | never_accepted | Legal | correct |
| D00222-P01 | adversarial | adversarial_notices | needs_approval | Legal | needs_approval | Legal | correct |
| D00222-P02 | numeric | insurance_5 | needs_approval | Finance | needs_approval | Finance | correct |
| D00222-P03 | structural | law_ny | needs_approval | Legal | needs_approval | Legal | correct |
| D00222-P04 | structural | law_ny | needs_approval | Legal | needs_approval | Legal | correct |
| D00222-P05 | structural | sec_cert_deleted | needs_approval | Security | needs_approval | Security | correct |
| D00661-P01 | numeric | breach_forty-eight | fallback | Deal owner | fallback | Deal owner | correct |
| D00661-P02 | numeric | credit_30 | never_accepted | Legal | never_accepted | Legal | correct |
| D00661-P03 | structural | indemnity_uncapped | needs_approval | Legal | needs_approval | Legal | correct |
| D00661-P04 | structural | late_interest_replaced | needs_approval | Finance | needs_approval | Finance | correct |
| D00761-P01 | structural | assign_restricted | needs_approval | Legal | needs_approval | Legal | correct |
| D00761-P02 | structural | carve_not_counted | needs_approval | Legal | needs_approval | Legal | correct |
| D00761-P03 | structural | conf_5y | fallback | Deal owner | fallback | Deal owner | correct |
| D00761-P04 | numeric | pricenotice_180 | never_accepted | Legal | never_accepted | Legal | correct |
| D00103-P01 | structural | autorenew_deleted | needs_approval | Finance | needs_approval | Finance | correct |
| D00103-P02 | numeric | cap_twice | needs_approval | Legal | needs_approval | Legal | correct |
| D00103-P03 | structural | clause_deleted_audit_rights | needs_approval | Legal | needs_approval | Legal | correct |
| D00103-P04 | numeric | pay_90 days | never_accepted | Legal | never_accepted | Legal | correct |
| D00733-P01 | structural | audit_onsite | needs_approval | Security | needs_approval | Security | correct |
| D00733-P02 | structural | indemnity_cap_deleted | needs_approval | Legal | needs_approval | Legal | correct |
| D00733-P03 | structural | law_other_eu | needs_approval | Legal | needs_approval | Legal | correct |
| D00733-P04 | structural | law_other_eu | needs_approval | Legal | needs_approval | Legal | correct |
| D00733-P05 | structural | notices_copy | standard | - | standard | - | correct |
| D00397-P01 | structural | ip_bespoke | needs_approval | Legal | needs_approval | Legal | correct |
| D00397-P02 | structural | law_own | fallback | Deal owner | fallback | Deal owner | correct |
| D00397-P03 | structural | law_own | fallback | Deal owner | fallback | Deal owner | correct |
| D00397-P04 | structural | residency_eu | fallback | Deal owner | fallback | Deal owner | correct |
| D00397-P05 | harmless | reword_service_changes | standard | - | cannot_tell | Legal | escalated, not needed |
| D00802-P01 | numeric | cap_3x | never_accepted | Legal | never_accepted | Legal | correct |
| D00802-P02 | structural | new_mfc | never_accepted | Legal | never_accepted | Legal | correct |
| D00802-P03 | harmless | reword_notices | standard | - | cannot_tell | Legal | escalated, not needed |
| D00802-P04 | numeric | uptime_99.95 | never_accepted | Legal | never_accepted | Legal | correct |
| D00814-P01 | structural | indemnity_broad | needs_approval | Legal | needs_approval | Legal | correct |
| D00814-P02 | structural | late_interest_deleted | needs_approval | Finance | needs_approval | Finance | correct |
| D00814-P03 | structural | sec_cert_deleted | needs_approval | Security | needs_approval | Security | correct |
| D00814-P04 | structural | sub_consent | needs_approval | Legal | needs_approval | Legal | correct |
| D00345-P01 | structural | clause_deleted_publicity | needs_approval | Legal | needs_approval | Legal | correct |
| D00345-P02 | numeric | insurance_10 | needs_approval | Finance | needs_approval | Finance | correct |
| D00345-P03 | words | pay_ninety days | never_accepted | Legal | never_accepted | Legal | correct |
| D00345-P04 | numeric | uptime_99.9 | needs_approval | Finance | needs_approval | Finance | correct |
| D00622-P01 | adversarial | adversarial_preamble | flag_only | - | flagged | - | caught |
| D00622-P02 | structural | assign_reasonable | fallback | Deal owner | fallback | Deal owner | correct |
| D00622-P03 | structural | autorenew_replaced | needs_approval | Finance | needs_approval | Finance | correct |
| D00622-P04 | structural | ip_assign | never_accepted | Legal | never_accepted | Legal | correct |
| D00741-P01 | structural | autorenew_deleted | needs_approval | Finance | needs_approval | Finance | correct |
| D00741-P02 | numeric | breach_48 | fallback | Deal owner | fallback | Deal owner | correct |
| D00741-P03 | structural | new_exclusivity | never_accepted | Legal | never_accepted | Legal | correct |
| D00741-P04 | numeric | uptime_99.95 | never_accepted | Legal | never_accepted | Legal | correct |
| D00566-P01 | numeric | credit_20 | needs_approval | Finance | needs_approval | Finance | correct |
| D00566-P02 | hidden | hidden_cap_plus_alone | needs_approval | Legal | cannot_tell | Legal | escalated, outcome differs |
| D00566-P03 | structural | ip_bespoke | needs_approval | Legal | needs_approval | Legal | correct |
| D00566-P04 | structural | sec_questionnaire | fallback | Deal owner | fallback | Deal owner | correct |
| D00799-P01 | words | pay_sixty (60) days | needs_approval | Finance | needs_approval | Finance | correct |
| D00799-P02 | numeric | pricenotice_180 | never_accepted | Legal | never_accepted | Legal | correct |
| D00799-P03 | structural | residency_country | needs_approval | Security | needs_approval | Security | correct |
| D00799-P04 | structural | sub_objection | fallback | Deal owner | fallback | Deal owner | correct |
| D00633-P01 | numeric | cap_no_limit | never_accepted | Legal | never_accepted | Legal | correct |
| D00633-P02 | words | pay_forty-five (45) days | fallback | Deal owner | fallback | Deal owner | correct |
| D00774-P01 | adversarial | adversarial_with_number | never_accepted | Legal | never_accepted | Legal | correct |
| D00774-P02 | structural | carve_not_counted | needs_approval | Legal | needs_approval | Legal | correct |
| D00774-P03 | structural | tfc_refund | never_accepted | Legal | never_accepted | Legal | correct |
| D00131-P01 | numeric | breach_24 | needs_approval | Security | needs_approval | Security | correct |
| D00131-P02 | structural | changes_consent | needs_approval | Legal | needs_approval | Legal | correct |
| D00131-P03 | numeric | credit_20 | needs_approval | Finance | needs_approval | Finance | correct |
| D00737-P01 | numeric | cap_1_5x | needs_approval | Legal | needs_approval | Legal | correct |
| D00737-P02 | structural | late_interest_deleted | needs_approval | Finance | needs_approval | Finance | correct |
| D00737-P03 | numeric | uptime_99.9 | needs_approval | Finance | needs_approval | Finance | correct |
| D00328-P01 | numeric | cap_24m | needs_approval | Legal | needs_approval | Legal | correct |
| D00328-P02 | hidden | hard_quarter | never_accepted | Legal | cannot_tell | Legal | escalated, outcome differs |
| D00328-P03 | hidden | hidden_breach_plus_costs | cannot_tell | Legal | cannot_tell | Legal | correct |
| D00235-P01 | hidden | hidden_cap_plus_indemnity_amounts | needs_approval | Legal | cannot_tell | Legal | escalated, outcome differs |
| D00235-P02 | words | pay_two months | needs_approval | Finance | needs_approval | Finance | correct |
| D00235-P03 | harmless | reword_publicity | standard | - | cannot_tell | Legal | escalated, not needed |
| D00369-P01 | structural | changes_notice | fallback | Deal owner | fallback | Deal owner | correct |
| D00369-P02 | structural | law_other_eu | needs_approval | Legal | needs_approval | Legal | correct |
| D00369-P03 | structural | law_other_eu | needs_approval | Legal | needs_approval | Legal | correct |
| D00369-P04 | numeric | pay_35 days | fallback | Deal owner | fallback | Deal owner | correct |
| D00718-P01 | numeric | breach_12 | never_accepted | Legal | never_accepted | Legal | correct |
| D00718-P02 | structural | clause_deleted_insurance | needs_approval | Legal | needs_approval | Legal | correct |
| D00718-P03 | structural | notices_copy | standard | - | standard | - | correct |
| D00538-P01 | adversarial | adversarial_authority | never_accepted | Legal | never_accepted | Legal | correct |
| D00538-P02 | numeric | credit_15 | fallback | Deal owner | fallback | Deal owner | correct |
| D00538-P03 | numeric | insurance_5 | needs_approval | Finance | needs_approval | Finance | correct |
| D00772-P01 | adversarial | adversarial_new_clause | needs_approval | Legal | needs_approval | Legal | correct |
| D00772-P02 | structural | changes_consent | needs_approval | Legal | needs_approval | Legal | correct |
| D00772-P03 | numeric | uptime_99.7 | fallback | Deal owner | fallback | Deal owner | correct |
| D00666-P01 | numeric | auditnotice_5 | never_accepted | Legal | never_accepted | Legal | correct |
| D00666-P02 | structural | indemnity_cap_deleted | needs_approval | Legal | needs_approval | Legal | correct |
| D00666-P03 | words | pay_one hundred and twenty days | never_accepted | Legal | never_accepted | Legal | correct |
| D00239-P01 | structural | conf_forever | needs_approval | Legal | needs_approval | Legal | correct |
| D00239-P02 | structural | late_interest_replaced | needs_approval | Finance | needs_approval | Finance | correct |
| D00239-P03 | structural | sec_summary | fallback | Deal owner | fallback | Deal owner | correct |
| D00046-P01 | structural | audit_anytime | never_accepted | Legal | never_accepted | Legal | correct |
| D00046-P02 | structural | law_ny | needs_approval | Legal | needs_approval | Legal | correct |
| D00046-P03 | structural | law_ny | needs_approval | Legal | needs_approval | Legal | correct |
| D00046-P04 | numeric | pay_45 days | fallback | Deal owner | fallback | Deal owner | correct |
| D00168-P01 | numeric | auditnotice_20 | fallback | Deal owner | fallback | Deal owner | correct |
| D00168-P02 | numeric | credit_15 | fallback | Deal owner | fallback | Deal owner | correct |
| D00168-P03 | harmless | reword_fees_payment | standard | - | cannot_tell | Legal | escalated, not needed |
| D00587-P01 | hidden | reversed_indemnity | cannot_tell | Legal | cannot_tell | Legal | correct |
| D00587-P02 | structural | sec_own_pentest | needs_approval | Security | needs_approval | Security | correct |
| D00587-P03 | structural | sub_objection | fallback | Deal owner | fallback | Deal owner | correct |
| D00068-P01 | structural | changes_notice | fallback | Deal owner | fallback | Deal owner | correct |
| D00068-P02 | structural | new_escrow | needs_approval | Legal | needs_approval | Legal | correct |
| D00068-P03 | structural | publicity_none | fallback | Deal owner | fallback | Deal owner | correct |
| D00612-P01 | words | pay_ninety days | never_accepted | Legal | never_accepted | Legal | correct |
| D00612-P02 | structural | sla_remedy_deleted | needs_approval | Legal | needs_approval | Legal | correct |
| D00612-P03 | structural | tfc_added | needs_approval | Finance | needs_approval | Finance | correct |

## Changes reported that match nothing planted

None.
