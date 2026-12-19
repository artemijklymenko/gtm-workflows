# Rollup check (read only)

Expected value = sum, max or min of the source line property over the line items HubSpot reports as associated.

| Rollup | Function | Source property | Quotes | Matched | Mismatched | Blank | Distinct expected values |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nb_ru_annual_list` | sum | `nb_line_annual_list` | 44 | 44 | 0 | 0 | 15 |
| `nb_ru_annual_net` | sum | `nb_line_annual_net` | 44 | 44 | 0 | 0 | 26 |
| `nb_ru_recurring_lines` | sum | `nb_line_is_recurring` | 44 | 44 | 0 | 0 | 3 |
| `nb_ru_bad_lines` | sum | `nb_line_bad` | 44 | 44 | 0 | 0 | 1 |
| `nb_ru_missing_term_lines` | sum | `nb_line_missing_term` | 44 | 44 | 0 | 0 | 2 |
| `nb_ru_no_list_price_lines` | sum | `nb_line_no_list_price` | 44 | 44 | 0 | 0 | 2 |
| `nb_ru_no_autorenew_lines` | sum | `nb_line_no_autorenew` | 44 | 44 | 0 | 0 | 3 |
| `nb_ru_one_time_credit_lines` | sum | `nb_line_one_time_credit` | 44 | 44 | 0 | 0 | 1 |
| `nb_ru_term_max` | max | `nb_line_term_hi` | 44 | 44 | 0 | 0 | 12 |
| `nb_ru_term_min` | min | `nb_line_term_lo` | 44 | 44 | 0 | 0 | 12 |

## Mismatches

None.

## Quotes with no associated line items (what a rollup returns with no lines)

- dd-credit-only-zero-list (in the case list: False): nb_ru_annual_list=blank, nb_ru_annual_net=blank, nb_ru_recurring_lines=blank, nb_ru_bad_lines=blank, nb_ru_missing_term_lines=blank, nb_ru_no_list_price_lines=blank, nb_ru_no_autorenew_lines=blank, nb_ru_one_time_credit_lines=blank, nb_ru_term_max=blank, nb_ru_term_min=blank
- ex05-finance-hidden-discount-and-credit (in the case list: False): nb_ru_annual_list=blank, nb_ru_annual_net=blank, nb_ru_recurring_lines=blank, nb_ru_bad_lines=blank, nb_ru_missing_term_lines=blank, nb_ru_no_list_price_lines=blank, nb_ru_no_autorenew_lines=blank, nb_ru_one_time_credit_lines=blank, nb_ru_term_max=blank, nb_ru_term_min=blank
- ex09-deal-desk-one-time-credit (in the case list: False): nb_ru_annual_list=blank, nb_ru_annual_net=blank, nb_ru_recurring_lines=blank, nb_ru_bad_lines=blank, nb_ru_missing_term_lines=blank, nb_ru_no_list_price_lines=blank, nb_ru_no_autorenew_lines=blank, nb_ru_one_time_credit_lines=blank, nb_ru_term_max=blank, nb_ru_term_min=blank
- one-time-credit (in the case list: False): nb_ru_annual_list=blank, nb_ru_annual_net=blank, nb_ru_recurring_lines=blank, nb_ru_bad_lines=blank, nb_ru_missing_term_lines=blank, nb_ru_no_list_price_lines=blank, nb_ru_no_autorenew_lines=blank, nb_ru_one_time_credit_lines=blank, nb_ru_term_max=blank, nb_ru_term_min=blank

## Other

None.
