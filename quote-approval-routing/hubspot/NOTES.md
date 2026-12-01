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

- Learned: quotes and line items both accept calculation properties. Create is `POST /crm/v3/properties/{object}` with `fieldType: calculation_equation`, `type`, `groupName` and `calculationFormula`. Created so far: 13 line item calculations and 6 quote calculations. (`state/properties.json`)
- Learned: a calculation can read another calculation on the same object (`c_mul + 1` gave 15 for input 7). (run 46662368333)
- Learned: HubSpot stores `=` as `equals` in the saved formula text. Sent `string(x) = 'a'`, stored `string(x) equals 'a'`. Both are accepted on input. (`results/create_properties.json`, run 46668171809)
- Learned: the longest formula accepted so far is 692 characters (`nb_line_bad`). The longest generated formula, `nb_fix_messages` (1,343 characters), has not been tried: it waits for the rollups.

### Formula grammar the API accepted

- `if c then a else b`, with no `endif`. `if c then a elseif d then b else z`. (run 46663411433)
- `if c then a endif` (no else) is accepted. A false condition gives blank. (run 46663411433)
- Nested `if` in parentheses: `if a then (if b then 'x' else 'y') else 'z'`. Without parentheses it also parsed; the generator always uses them. (run 46663411433)
- `=`, `equals`, `!=`, `<`, `<=`, `>`, `>=`, `and`, `or`, `not`. (rounds 2 to 4)
- `round_nearest(x, 2)`, `round_down(x, 0)`, `max(a, b)`, `is_present`, `string()`, `bool()`. (rounds 1 to 4)
- `(if is_present(x) then x else 0) + 1`. (run 46664138134)
- `round_nearest(0 / 3, 2)` was read back as the text `0.00`; `round_nearest(7 / 3, 2)` as `2.33`. Property values come back as strings. (run 46663411433)

### Formula grammar the API refused

- `... else ... endif`. Exact text: `Unable to parse calculation formula in line 1 and column 45 (ParserException)`, the column on `endif`. (run 46662368333, `results/probe_results_run1.json`)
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
- So the 10 rollups must be made in the UI. The list is in `results/ROLLUPS_TO_CREATE_IN_UI.md`. The 21 quote calculations that read them are not created yet.
- Not verified: whether the UI lets the internal name be set, and what a sum, min or max rollup gives for a quote with no lines (blank or 0). The generator copes with either.

## Property definitions

- Learned: a select needs `options` as `{label, value, displayOrder}` objects. A checkbox (`type: bool`, `fieldType: booleancheckbox`) was accepted with Yes and No options (`value` true and false). The generated JSON keeps plain strings; `step_create_properties.py` converts them.
- Learned: the group is created with `POST /crm/v3/properties/{object}/groups`. A second create returns 409 `GROUP_EXISTS`.
- Learned: archiving a property is `DELETE /crm/v3/properties/{object}/{name}`, 204.
- Learned: updating a calculation formula with `PATCH` returns 200.

## Records

- Learned: a quote can be created through the API with `hs_title` and `hs_expiration_date` (value `2027-12-31`). A line item can be created with `name`, `price`, `quantity` and custom inputs, with no association. (rounds 3 and 4)
- Learned: a calculated property is filled in on a record created after the property exists, within seconds. A record that existed before the property was created was not recalculated within 60 seconds (run 46663411433, blank line item). Create the records after the properties.
- Not verified: how long a rollup takes to fill, because none exists.
- Not verified: associating a line item with a quote. No probe did it: every probe line item was created with no association (`results/probe_results_run1.json` to `run4.json`). The seed step uses the default association call and reads it back.
- Not verified: creating a quote with `hs_currency` set to `EUR`. The account's company currency is USD (`discovery/account.json`), and no probe set a currency. The seed step stops on the first error and records the reply.
- Not verified: whether a rollup can sum, min or max a calculated line item property. The UI source list will show it when the rollups are made.

## Rounding

- Not verified: how HubSpot rounds an exact half such as 10.005. No half case was run.

## Where the docs were wrong or silent

- The docs list only `max`, `min`, `is_present`, `contains`, `concatenate`, `number_to_string`, `string_to_number` for the API grammar. The API also accepted `round_nearest`, `round_down`, `string()`, `bool()`, `equals`, `not` and `elseif`.
- The docs show `if ... endif` for every `if`. The API accepts `endif` only on an `if` with no `else`.
- The docs do not say which objects accept calculations. Quotes and line items do.
- The docs do not mention rollups in the properties API. The API refuses them.

## Probe history

Four probe rounds, each in its own file under `results/`: `probe_results_run1.json` to `probe_results_run4.json`. All `nb_probe_*` properties were archived. The NB-TEST probe records stay (no deletes allowed).
