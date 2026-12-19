# Nethbrook data

Synthetic data for a fictional company, built so that several projects in this repo can share one set of numbers. Read `DESIGN.md` for the why. Read `PLANTED_PATTERNS.md` for the behaviours hidden in the data. Company facts are in `../company/README.md`.

All people, companies and numbers are invented. Account, customer, rep and person names are generated, and any match with a real company or person is a coincidence.

## Regenerate

From the repo root:

```
pip install -r data/requirements.txt
python data/generate.py
python -m pytest data/tests -q
```

`generate.py` takes one seed from `generator_config.yaml` (key `seed`). Two runs give byte-identical files. `--out FOLDER` writes somewhere else. The generator takes about one second.

## Files

| File | What it is |
|---|---|
| `generate.py` | The one command. Calls the modules in `generator/` in order. |
| `generator_config.yaml` | Every behaviour number. The seed lives here. |
| `generator/` | Small modules, one job each (see below). |
| `tests/` | `test_integrity.py` checks the files are consistent. `test_patterns.py` checks the planted patterns can be found again. |
| `out/` | The generated CSV files, committed. |

Modules in `generator/`: `common.py` (config, random and date helpers, CSV writer), `reference.py` (reps, segments, products), `names.py` (company name word lists), `accounts.py`, `deal_config.py` (what a deal contains and its terms), `lifecycle.py` (one deal from creation to its end), `deals.py` (legacy customers, daily deal flow, expansions), `deal_tables.py` (deals, history, snapshots), `customers.py`, `health.py`, `solutions.py`, `quotes.py`.

## Conventions

- Dates are `YYYY-MM-DD`. Timestamps are `YYYY-MM-DDTHH:MM:SS`, with no time zone.
- Money is EUR. Column names ending in `_eur` are EUR.
- A blank cell means no value.
- Booleans are `true` / `false`.
- The window is 2025-12-01 to 2026-11-30. "As of" means 2026-11-30.
- `deals.csv` holds the state as of 2026-11-30. `deal_snapshots_weekly.csv` holds 52 Mondays, 2025-12-01 to 2026-11-23.
- A deal that closes on a Monday is still open in that Monday's snapshot. The snapshot is taken at 00:00. A stage change counts if its timestamp is before 00:00 on the Monday.
- Some history starts before the window. Deals have a `cohort` column: `in_window` (created inside the window), `pre_window` (created from 2025-09-01 and still open on 2025-12-01, or won before it), `legacy_customer` (the single won deal behind a customer that was signed before the window). Deals lost before 2025-12-01 are not in the data. For rates and comparisons use `in_window` deals.

## Tables

Row counts are for the committed files.

### reps.csv (20 rows)

| Column | Meaning |
|---|---|
| rep_id | R01 to R20 |
| name | Invented name |
| role | VP Sales, Sales Manager, Account Executive, SDR, Head of Finance, RevOps Lead, Customer Success Manager |
| manager_id | rep_id of the manager. Blank for the VP Sales and Head of Finance |
| start_date | Start date. All are before the window |
| segments_covered | AEs only. Segment ids separated by `;` |
| annual_quota_eur | AEs only. Annual bookings quota |

### segments.csv (6 rows)

| Column | Meaning |
|---|---|
| segment_id | LOG_MM, LOG_ENT, FS_SMB, FS_MM, RET_MM, HC_MM |
| name | For example "Logistics Mid-Market" |
| vertical | Logistics, Field Services, Retail, Healthcare |
| size_band | SMB, Mid-Market, Enterprise |
| min_employees, max_employees | Employee range of the band |

### products.csv (8 rows)

| Column | Meaning |
|---|---|
| product_id | For example SEAT_BUSINESS |
| name | Product name used on quote lines |
| kind | `recurring` or `one_time` |
| unit | `seat_month` (per seat per month), `year` (flat per year), `once` |
| list_price | List price in EUR for one unit |
| tier | Team, Business or Enterprise for platform seats. Blank otherwise |
| currency | EUR |

### accounts.csv (600 rows)

| Column | Meaning |
|---|---|
| account_id | A0001 and up |
| name | Invented company name |
| segment_id | One of the six segments |
| industry | Sub-industry within the vertical |
| employees | Headcount, inside the segment's band |
| country | European country |
| owner_ae_id | AE who owns the account. Always an AE who covers the segment |
| is_customer | `true` if the account has a closed-won deal |
| created_date | When the account was created. Can be before the window |
| field_workers | Number of field workers (drivers, technicians, nurses, store staff) |
| number_of_sites | Number of sites or depots |
| current_tooling | spreadsheets, legacy_scheduling_software, competitor_tool, in_house_tool, none |
| hiring_field_staff | `yes` or `no` |

### deals.csv (958 rows)

| Column | Meaning |
|---|---|
| deal_id | D00001 and up, in order of creation |
| account_id | Account |
| owner_ae_id | AE who owns the deal. Usually the account owner. About 11 percent are handled by an AE who does not cover the segment |
| segment_id | Same as the account's segment |
| source | `inbound`, `outbound_sdr`, `partner`, `expansion` |
| sourced_by_sdr_id | SDR for `outbound_sdr` deals. Blank otherwise |
| cohort | `in_window`, `pre_window`, `legacy_customer` |
| created_date | Date the deal was created |
| amount_eur | Annual recurring amount after discount. Before Proposal it is a rough estimate. From Proposal on it does not change |
| seats | Seats in the deal. 0 for an add-on only expansion |
| tier | Team, Business or Enterprise |
| current_stage | Stage as of 2026-11-30, or the final stage |
| forecast_category | Pipeline, Best Case, Commit for open deals. `Closed` for won and lost deals |
| close_date | Actual close date for closed deals. Current expected close date for open deals. Can be in the past for stuck deals |
| close_date_type | `actual` or `expected` |
| outcome | `won`, `lost`, `open` |
| loss_reason | For lost deals: No decision, Price, Competitor, Product gap, Timing |
| contract_term_months | 12 is standard. 1 means month-to-month. 24 and 36 are exceptions |
| payment_terms_days | 30 is standard. 45 and 60 are exceptions |
| discount_pct | Total discount off list, in percent |

### deal_stage_history.csv (4,238 rows)

One row per stage change, including the first row when the deal is created.

| Column | Meaning |
|---|---|
| deal_id | Deal |
| change_seq | 1, 2, 3 and so on per deal |
| from_stage | Blank on the first row |
| to_stage | Discovery, Qualified, Solution Fit, Proposal, Negotiation, Closed Won, Closed Lost |
| changed_at | Timestamp of the change |
| amount_eur | Deal amount after the change |

Stages only move forward. A deal skips no stage except that lost deals leave from wherever they are.

### deal_snapshots_weekly.csv (14,874 rows)

Every Monday, every deal that was open at 00:00.

| Column | Meaning |
|---|---|
| snapshot_date | The Monday |
| deal_id | Deal |
| stage | Stage at that moment |
| amount_eur | Amount at that moment |
| expected_close_date | Expected close date entered by the rep at that moment. Changes when the rep pushes the date |
| forecast_category | Pipeline, Best Case or Commit at that moment |

### customers.csv (131 rows)

One row per account with a closed-won deal.

| Column | Meaning |
|---|---|
| customer_id | C0001 and up, in order of contract start |
| account_id | Account |
| segment_id | Segment |
| first_won_deal_id | The first closed-won new-business deal |
| status | `active`, `churned`, `downgraded` |
| contract_start_date | A few days after the first deal closed |
| contract_term_months | Term of the first deal |
| renewal_date | Next renewal after 2026-11-30. For churned customers, the date the contract ended |
| arr_booked_eur | Sum of all won deal amounts for the account |
| arr_current_eur | `arr_booked_eur`, or lower after a downgrade, or 0 after churn |
| seats_purchased | Seats under contract now (or at churn) |
| csm_id | Customer Success Manager |
| churn_or_downgrade_date | Blank for active customers |

### customer_health_inputs_monthly.csv (955 rows)

Raw monthly inputs. No health score is computed. One row per customer per month while the customer is under contract (from the contract start month to the churn month).

| Column | Meaning |
|---|---|
| customer_id | Customer |
| month | First day of the month, from 2025-12-01 to 2026-11-01 |
| seats_purchased | Seats under contract at month end |
| active_seats | Seats with activity that month. Divide by `seats_purchased` for the usage share |
| weekly_usage_trend_pct | Percent change in weekly active use over the month |
| tickets_opened | Support tickets opened that month |
| invoice_days_late_90d | Average days late on invoices paid in the last 90 days. 0 means on time |
| last_exec_touch_date | Date of the last executive contact up to month end |
| survey_score | 0 to 10. Only in survey months (Feb, May, Aug, Nov) and only if the customer replied |

### solutions.csv (15 rows)

| Column | Meaning |
|---|---|
| solution_id | S01 to S15 |
| name | For example "Payroll export" |
| description | One line |
| effort | Build effort, 1 (small) to 5 (large) |

### solution_requests.csv (220 rows)

| Column | Meaning |
|---|---|
| request_id | SR0001 and up |
| customer_id | Customer that asked |
| solution_id, solution | The solution requested |
| requested_date | Date of the request |
| request_text | Raw one-line text, as a CSM might log it |
| value_to_customer | 1 to 5 |
| value_to_us | 1 to 5. Higher for larger customers |
| effort | 1 to 5. Same for every request for a solution |
| stage | Open, Qualified, Committed, Built, Sold, Declined |

### quotes.csv (150 rows)

One quote per deal, for deals that entered Proposal inside the window.

| Column | Meaning |
|---|---|
| quote_id | Q0001 and up |
| deal_id, account_id, owner_ae_id | Links |
| created_date | Shortly after the deal entered Proposal |
| status | accepted, rejected, expired, sent, in_review, draft |
| currency | EUR |
| payment_terms_days | Blank for a few quotes (missing) |
| quote_level_discount_pct | Extra discount on the whole quote, on top of line discounts. 0 for most |
| term_months | Contract term. Same as the deal |
| list_annual_recurring_eur | Annual recurring list value of all recurring lines |
| net_annual_recurring_eur | Annual recurring value after line and quote discounts |
| one_time_total_eur | One-time total after the quote discount |
| total_contract_value_eur | `net_annual_recurring_eur` x `term_months` / 12 + `one_time_total_eur` |

### quote_line_items.csv (366 rows)

| Column | Meaning |
|---|---|
| quote_id, line_number | Key |
| name | Product name, or "Service credit" |
| kind | `recurring` or `one_time` |
| unit | `seat_month`, `year`, `once` |
| list_unit_price | List price per unit. Negative for a credit |
| unit_price | `list_unit_price` x (1 - `line_discount_pct` / 100), rounded to cents |
| quantity | Seats, or 1 for flat fees |
| line_discount_pct | Discount on this line |
| billing_frequency | monthly, quarterly, annually. Blank for one-time lines |
| term_months | Blank for one-time lines |
| auto_renew | `true` / `false`. Blank for one-time lines |
| line_value_eur | Recurring lines: annual value (`unit_price` x `quantity` x 12 for seat lines, x 1 for flat fees). One-time lines: the one-time charge. Before the quote-level discount |

## Row counts and size

| File | Rows |
|---|---|
| reps | 20 |
| segments | 6 |
| products | 8 |
| accounts | 600 |
| deals | 958 (682 in_window, 246 pre_window, 30 legacy_customer) |
| deal_stage_history | 4,238 |
| deal_snapshots_weekly | 14,874 |
| customers | 131 (116 active, 11 churned, 4 downgraded) |
| customer_health_inputs_monthly | 955 |
| solutions | 15 |
| solution_requests | 220 |
| quotes | 150 |
| quote_line_items | 366 |

Total size of `out/`: about 1.4 MB.
