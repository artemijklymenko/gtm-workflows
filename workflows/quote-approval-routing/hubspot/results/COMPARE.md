Mode: FULL (13 line values and 5 quote values per quote)
Result: PASS

## Counts

- Quotes in the case list: 44
- Matched: 44
- Mismatched: 0
- Not calculated (still blank at the last read): 0
- Failed another check (association, input changed by HubSpot, unreadable): 0
- Not seeded or not read: 0
- Values checked: 1325; matched 1325; mismatched 0; not calculated 0
- Reads used: 1 of at most 6, 15 seconds apart
- Tolerance: a difference under 0.005 (half the rounding step) on annual list, annual net, effective discount and the two line annual values. Every other number is exact. Text is exact.

## Quotes

| Case | Category | Expected outcome | Actual outcome | Expected approver | Actual approver | Values matched | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ex01-auto-approved-standard | example | auto_approved | auto_approved | none | none | 44 of 44 | match |
| ex02-sales-manager-discount | example | approval_required | approval_required | sales_manager | sales_manager | 18 of 18 | match |
| ex03-vp-sales-36-month-term | example | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| ex04-finance-net-45 | example | approval_required | approval_required | finance | finance | 18 of 18 | match |
| ex06-sales-manager-month-to-month | example | approval_required | approval_required | sales_manager | sales_manager | 18 of 18 | match |
| ex07-fix-quote-level-discount | example | fix_and_resubmit | fix_and_resubmit | fix_and_resubmit | fix_and_resubmit | 31 of 31 | match |
| ex08-deal-desk-usd-mixed-terms | example | deal_desk | deal_desk | deal_desk | deal_desk | 31 of 31 | match |
| band-A-limit-at | discount_band_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| band-A-limit-over | discount_band_edge | approval_required | approval_required | sales_manager | sales_manager | 31 of 31 | match |
| band-B-limit-at | discount_band_edge | auto_approved | auto_approved | none | none | 31 of 31 | match |
| band-B-limit-over | discount_band_edge | approval_required | approval_required | sales_manager | sales_manager | 31 of 31 | match |
| tier-A-first-at | discount_tier_edge | auto_approved | auto_approved | none | none | 31 of 31 | match |
| tier-A-first-over | discount_tier_edge | approval_required | approval_required | sales_manager | sales_manager | 31 of 31 | match |
| tier-A-last-at | discount_tier_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| tier-A-last-over | discount_tier_edge | approval_required | approval_required | finance | finance | 31 of 31 | match |
| tier-B-first-at | discount_tier_edge | auto_approved | auto_approved | none | none | 31 of 31 | match |
| tier-B-first-over | discount_tier_edge | approval_required | approval_required | sales_manager | sales_manager | 31 of 31 | match |
| tier-B-last-at | discount_tier_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| tier-B-last-over | discount_tier_edge | approval_required | approval_required | finance | finance | 31 of 31 | match |
| tier-C-first-at | discount_tier_edge | auto_approved | auto_approved | none | none | 31 of 31 | match |
| tier-C-first-over | discount_tier_edge | approval_required | approval_required | sales_manager | sales_manager | 31 of 31 | match |
| tier-C-last-at | discount_tier_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| tier-C-last-over | discount_tier_edge | approval_required | approval_required | finance | finance | 31 of 31 | match |
| term-01m-autorenew | term_edge | approval_required | approval_required | sales_manager | sales_manager | 31 of 31 | match |
| term-01m-fixed | term_edge | deal_desk | deal_desk | deal_desk | deal_desk | 31 of 31 | match |
| term-02m | term_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| term-11m | term_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| term-12m | term_edge | auto_approved | auto_approved | none | none | 31 of 31 | match |
| term-13m | term_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| term-23m | term_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| term-24m | term_edge | auto_approved | auto_approved | none | none | 31 of 31 | match |
| term-25m | term_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| term-35m | term_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| term-36m | term_edge | approval_required | approval_required | vp_sales | vp_sales | 31 of 31 | match |
| term-37m | term_edge | approval_required | approval_required | finance | finance | 31 of 31 | match |
| net-30 | payment_edge | auto_approved | auto_approved | none | none | 31 of 31 | match |
| net-31 | payment_edge | approval_required | approval_required | finance | finance | 31 of 31 | match |
| net-60 | payment_edge | approval_required | approval_required | finance | finance | 31 of 31 | match |
| net-61 | payment_edge | deal_desk | deal_desk | deal_desk | deal_desk | 31 of 31 | match |
| fix-no-payment-terms | precheck_fix | fix_and_resubmit | fix_and_resubmit | fix_and_resubmit | fix_and_resubmit | 31 of 31 | match |
| fix-line-without-term | precheck_fix | fix_and_resubmit | fix_and_resubmit | fix_and_resubmit | fix_and_resubmit | 31 of 31 | match |
| dd-no-recurring-lines | precheck_deal_desk | deal_desk | deal_desk | deal_desk | deal_desk | 18 of 18 | match |
| dd-no-list-price | precheck_deal_desk | deal_desk | deal_desk | deal_desk | deal_desk | 31 of 31 | match |
| rounding-probe-exact-half | rounding_probe | approval_required | approval_required | sales_manager | sales_manager | 31 of 31 | match |

## Rounding probe (what HubSpot returned, as text)

- rounding-probe-exact-half: nb_annual_list 40000.00, nb_annual_net 35998.00, nb_effective_discount_pct 10.01

## Mismatches

None.

## Not calculated (still blank at the last read)

None.

## Other failures

None.
