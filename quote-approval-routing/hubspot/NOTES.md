# Notes: what HubSpot's API actually did

Everything marked "Learned" was read from the developer test account (portal 000000000) on 2026-12-01. The source is
named for each item: a run ID, and a file in `results/` or `discovery/`. Where the docs and the API disagree, the API wins.
Items marked "Not verified" were not tried or not read.

## Account

- Learned: `accountType` is `DEVELOPER_TEST`, data hosting `eu1`, company currency USD. The account-info reply has no hub or tier fields. (`discovery/account.json`, run 46661825118)
- Learned: the account held 0 quotes, 0 line items, 0 deals and 0 products before the build. Quotes had 209 properties and line items 140, none custom. (`discovery/properties_summary.json`)
- Learned: the 7 standard properties the mapping uses all exist: `hs_title`, `hs_currency` on quotes; `name`, `price`, `quantity`, `hs_discount_percentage`, `recurringbillingfrequency` on line items.
- Learned: a quote created through the API without a currency has a blank `hs_currency` (run 46664544142). The seed step must set it.

## Calculated properties

- Learned: quotes and line items both accept calculation properties. Create is `POST /crm/v3/properties/{object}` with `fieldType: calculation_equation`, `type`, `groupName` and `calculationFormula`. Created: 13 line item calculations and 27 quote calculations (all 56 properties exist). (`state/properties.json`, run 46681662580)
- Learned: a calculation can read another calculation on the same object (`c_mul + 1` gave 15 for input 7). (run 46662368333)
- Learned: HubSpot stores `=` as `equals` in the saved formula text. Sent `string(x) = 'a'`, stored `string(x) equals 'a'`. Both are accepted on input. (`results/create_properties.json`, run 46668171809)
- Learned: the API accepted `nb_fix_messages` (1,343 characters) and `nb_rule_term` (1,279 characters), `max` with three arguments, a parenthesised `if` as a function argument, and a parenthesised `if` as the first operand of a comparison chain. All 21 quote calculations were created on the first try (run 46681662580). No length limit was reached. Created is not the same as correct: the values were checked in compare.

### Formula grammar the API accepted

- `if c then a else b`, with no `endif`. `if c then a elseif d then b else z`. (run 46663411433)
- `if c then a endif` (no else) is accepted. A false condition gives blank. (run 46663411433)
- Nested `if` in parentheses: `if a then (if b then 'x' else 'y') else 'z'`. Without parentheses it also parsed; the generator always uses them. (run 46663411433)
- `=`, `equals`, `!=`, `<`, `<=`, `>`, `>=`, `and`, `or`, `not`. (rounds 2 to 4)
- `round_nearest(x, 2)`, `round_down(x, 0)`, `max(a, b)`, `is_present`, `string()`, `bool()`. (rounds 1 to 4)
- `(if is_present(x) then x else 0) + 1`. (run 46664138134)
- `round_nearest(0 / 3, 2)` was read back as the text `0.00`; `round_nearest(7 / 3, 2)` as `2.33`. Property values come back as strings. (run 46663411433)

### Formula grammar the API refused

- `... else ... endif`. Exact text: `Unable to parse calculation formula in line 1 and column 45 (ParserException)`, the column on `endif`. (run 46662368333, probe round 1)
- A bare reference to a text calculation: `if nb_rule_payment_terms = 'none' ...`. Exact text: `Sub-expression output type: String is not compatible with input type: BigDecimal`. Text must be read as `string(name)`. (run 46667609333)

### Blank inputs (this decided the fail-closed design)

Assumption 1 was that a blank in a condition counts as false. It does not. (rounds 3 and 4)

- A comparison with a blank gives blank, and an `if` with a blank condition gives blank. The else branch does not run.
- `and` and `or` read left to right. `false and x` is false and `true or x` is true, whatever x is. A blank on the left gives blank. `true and blank` and `false or blank` give blank.
- `not (blank comparison)`, `bool(blank)`, `string(blank) = 'a'` and arithmetic, `max` and rounding with a blank give blank.
- `is_present(x)` is false for blank and true for 0.
- `is_present(x)` on a select, text or checkbox property is false even when a value is set. Use `is_present(string(x))` and `is_present(bool(x))`.
- Consequence, now in the generator: every comparison on a value that can be blank sits behind its own `is_present`, or the value is wrapped as `(if is_present(x) then x else 0)`. See CHANGELOG D2.
- Not verified: how `elseif` conditions and `max` behave with a blank (the simulator assumes blank), and the blank-input answer of a quote calculation that reads a real rollup.

## Rollups

- Learned: rollups cannot be created through the properties API. `fieldType: calculation_rollup` is refused with: `Invalid input JSON on line 1, column 91: Enum type must be one of: [calculation_equation, checkbox, phonenumber, number, textarea, booleancheckbox, file, text, date, html, select, radio]`. Three body shapes were tried; the error comes before any body field is read. (run 46662368333)
- Learned: HubSpot's own rollups show `fieldType: calculation_rollup` on read, with no rollup settings in the reply. (`discovery/line_items_calculated_properties.json`)
- So the 10 rollups were made by hand in the UI (list in `results/ROLLUPS_TO_CREATE_IN_UI.md`). The API confirms each exists with the exact internal name, `type` number, `fieldType` `calculation_rollup`, the property group of the time (now `nb_approval`), `numberDisplayHint` unformatted, read only value. (`discovery/rollups.json`, run 46681458420)
- Learned: the API does NOT show a rollup's aggregation, source object, source property or conditions. The v3 detail and the legacy v2 `named` read return the same keys for a rollup as for any other property, and nothing differs between the 10. The sources can only be proven by values: all 10 returned the sum, max or min of the intended line property on all 44 seeded quotes (`results/ROLLUP_CHECK.md`). `nb_ru_bad_lines` and `nb_ru_one_time_credit_lines` returned 0 everywhere, so for those two the data cannot tell a right source from a wrong one.
- Learned: a rollup over a quote with no associated lines is blank, not 0 (all 10, on 4 quotes). The rollups also worked for the 9 that showed a red outline on the source property in the UI edit view. What the outline means is not known.
- Learned: a rollup can sum, min and max a calculated line item property (all 10 sources are calculated properties).
- Learned: rollups were filled by the first read of compare, about a minute after association. Not measured closer.

## Property definitions

- Learned: a select needs `options` as `{label, value, displayOrder}` objects. A checkbox (`type: bool`, `fieldType: booleancheckbox`) was accepted with Yes and No options (`value` true and false). The generated JSON keeps plain strings; `step_create_properties.py` converts them.
- Learned: the group is created with `POST /crm/v3/properties/{object}/groups`. A second create returns 409 `GROUP_EXISTS`.
- Learned: archiving a property is `DELETE /crm/v3/properties/{object}/{name}`, 204.
- Learned: updating a calculation formula with `PATCH` returns 200.

## Records

- Learned: a quote can be created through the API with `hs_title` and `hs_expiration_date` (value `2027-12-31`). A line item can be created with `name`, `price`, `quantity` and custom inputs, with no association. (rounds 3 and 4)
- Learned: a calculated property is filled in on a record created after the property exists, within seconds. A record that existed before the property was created was not recalculated within 60 seconds (run 46663411433, blank line item). Create the records after the properties.
- Learned: `PUT /crm/v4/objects/line_items/{id}/associations/default/quotes/{quote id}` associates a line with a quote. 85 calls worked, and the quote's association list read back each line. (seed runs 46682107478 and 46685274210)
- Learned: a quote can be created with `hs_currency` `EUR` in a USD account, no setup needed. (seed run 46682107478; compare read the currency back unchanged.)
- Learned: a line item `price` must not be negative, on create or on update. Exact text: `Price: '-15000' was not valid (must not be negative)`, subCategory `INVALID_PRICE`, HTTP 400. Tried: create with -15000, -8000, -1000, -11875; update from 0 to -5 and -0.5. (`results/seed.json`, `results/probe_price.json`, run 46683100767.) So a credit cannot be a negative price. Not tried: a negative quantity (the formulas would call it unreadable), a discount amount field, or another property.
- Learned: compare read all 44 seeded quotes on the first read. Calculated line and quote values were present about a minute after creation, so no wait was needed. Forced recalculation was not used and was not needed.

## Rounding

- Learned: for list 40,000 and net 35,998, `nb_effective_discount_pct` came back `10.01` and `nb_route_outcome` `approval_required`, approver `sales_manager`. The engine also gives 10.01. So `round_nearest(10.005, 2)` rounded the half up here. One case only; other halves were not tried, and HubSpot's floating point may treat other halves differently. (case `rounding-probe-exact-half`, run 46685964311)

## Where the docs were wrong or silent

- The docs list only `max`, `min`, `is_present`, `contains`, `concatenate`, `number_to_string`, `string_to_number` for the API grammar. The API also accepted `round_nearest`, `round_down`, `string()`, `bool()`, `equals`, `not` and `elseif`.
- The docs show `if ... endif` for every `if`. The API accepts `endif` only on an `if` with no `else`.
- The docs do not say which objects accept calculations. Quotes and line items do.
- The docs do not mention rollups in the properties API. The API refuses them.

## Probe history

Four probe rounds. Their result files were removed on 2026-12-03 (see BUILD_LOG.md); the findings above and the run ids in BUILD_LOG.md are what remain. All `nb_probe_*` properties were archived. The NB-TEST probe records stay (no deletes allowed). A fifth probe, `probe_price`, left one line named `NB-TEST probe-negative-price` (price 0, no association).
