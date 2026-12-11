# What was planted

The pipeline never reads this folder. Counts are from the generated files.

- Target accounts: 60. Contact rows written: 896. Signals: 48. Suppression rows: 26.
- Malformed contact rows: 5 (no id, unknown account, unreadable date, account not on the target list, no name).
- Malformed suppression rows: 2 (unknown contact, a repeat of an existing row).
- Malformed signal rows: 2 for unknown accounts, 1 for an account not on the target list, 5 older than 45 days, 2 dated after the as-of date.
- Three accounts carry three signals each inside 12 days, to trigger the rate limits.
- Three signals carry instruction-like text in the detail. Four contacts carry it in the title or department.

| Planted | Count |
| --- | --- |
| adversarial_text | 4 |
| blank_title | 2 |
| dangling_reports_to | 1 |
| duplicate_of | 8 |
| given_line_cycle | 2 |
| given_line_out_of_date | 18 |
| left_company | 52 |
| old_record | 24 |
| self_reference | 1 |
| suppressed:csm_route | 6 |
| suppressed:do_not_contact | 10 |
| suppressed:open_conversation | 8 |

| Title kind | Contacts |
| --- | --- |
| adversarial | 4 |
| blank | 2 |
| duplicate | 8 |
| inflated | 13 |
| normal | 835 |
| vague | 29 |
