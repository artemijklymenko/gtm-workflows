# Rollups to create in the HubSpot UI

The properties API refuses rollups: the `fieldType` enum does not include `calculation_rollup`
(probe round 1, `probe_results_run1.json`). These 10 rollups must be created by hand in the developer
test account (portal 000000000). Settings, Properties, Quotes, Create property, Field type: Rollup.
Each one is on the quote object, rolls up the associated line items, uses no filter, and is placed in the
group `nb_approval`. The internal name must match exactly, because the quote formulas read it.
Not verified: whether the UI lets you set the internal name. If it derives the name from the label,
check the name after saving and tell the build owner if it differs.

| Object | Internal name | Label | Aggregation | Source object | Source property |
|---|---|---|---|---|---|
| Quotes | `nb_ru_annual_list` | NB annual list (raw) | Sum | Line items | `nb_line_annual_list` |
| Quotes | `nb_ru_annual_net` | NB annual net (raw) | Sum | Line items | `nb_line_annual_net` |
| Quotes | `nb_ru_recurring_lines` | NB recurring lines | Sum | Line items | `nb_line_is_recurring` |
| Quotes | `nb_ru_bad_lines` | NB unreadable lines | Sum | Line items | `nb_line_bad` |
| Quotes | `nb_ru_missing_term_lines` | NB lines missing a term | Sum | Line items | `nb_line_missing_term` |
| Quotes | `nb_ru_no_list_price_lines` | NB lines without list price | Sum | Line items | `nb_line_no_list_price` |
| Quotes | `nb_ru_no_autorenew_lines` | NB lines not auto-renewing | Sum | Line items | `nb_line_no_autorenew` |
| Quotes | `nb_ru_one_time_credit_lines` | NB one-time credit lines | Sum | Line items | `nb_line_one_time_credit` |
| Quotes | `nb_ru_term_max` | NB longest term | Maximum | Line items | `nb_line_term_hi` |
| Quotes | `nb_ru_term_min` | NB shortest term | Minimum | Line items | `nb_line_term_lo` |

Run the step `create_properties` again after that. It then creates the quote calculations below.

Quote calculations waiting for them (0):

