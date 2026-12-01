# Notes: what HubSpot's documentation says (read 2026-11-30)

These notes come from reading the docs only. Nothing here was tried against the sandbox, because the
`HUBSPOT_TOKEN` secret was missing (see BUILD_LOG.md). Where the docs and the live API disagree, the API wins.

## Calculated properties through the properties API

Source: https://developers.hubspot.com/docs/api-reference/latest/crm/properties/guide
and https://developers.hubspot.com/docs/api-reference/legacy/crm/properties/guide

- Create with `POST /crm/properties/{version}/{objectType}`.
- Required fields: `groupName`, `name`, `label`, `type`, `fieldType`.
- A calculated property uses `fieldType: "calculation_equation"`, `type` of `number`, `bool`, `string` or `enumeration`, and the formula in `calculationFormula`.
- Properties created through the API can only be edited through the API, not in the HubSpot UI.
- API formula grammar (differs from the UI grammar):
  - Properties are referenced by bare internal name, for example `price * quantity`. A bare name reads as a number. Wrap with `string(x)` for text and `bool(x)` for booleans.
  - Literals: `'text'` or `"text"`, numbers with an optional decimal point, `true`, `false`.
  - Operators: `+ - * /`, `< > <= >= = equals !=`, `and or not`. Everything except strings is case sensitive.
  - Conditionals: `if ... then ... [elseif ... then ...]* [else ...] endif`.
  - Functions listed: `max`, `min` (2 to 100 numbers), `is_present`, `contains`, `concatenate` (2 to 100 strings), `number_to_string`, `string_to_number`.
  - `round` is NOT listed for the API grammar. The UI grammar lists `round_nearest`, `round_up`, `round_down`, `coalesce`, `is_known`. Whether the API accepts them is open.
- Known community report (https://community.hubspot.com/t/error-creating-calculation-property-with-properties-api/73442): creating a calculation property that references other properties once returned a generic "There was a problem with the request." error. The suggested workaround was to create the property in the UI first and then set `calculationFormula` through the update endpoint.
- Not documented: which objects accept calculation properties. Discovery must test quotes and line items.

## Calculation properties in the UI

Source: https://knowledge.hubspot.com/properties/create-calculation-properties

- The UI grammar writes references as `[properties.name]` and conditionals as `if(cond, a, b)`.
- Functions: `abs max min power sqrt round_down round_nearest round_up if ifs coalesce is_known concatenate contains lowercase uppercase starts_with string_length number_to_string string_to_number` and date and currency functions.
- If any number property in a custom equation is empty, the result is empty, even with a constant in the formula. This matters: a blank input blanks the output. The design treats a blank `nb_required_approver` as deal desk.
- Custom equations can only use properties of the same object. That is why line values must be rolled up onto the quote.

## Rollup properties

- The UI article describes rollups (min, max, count, sum, average, earliest, latest) of associated records, with filters.
- The properties API reference (create property) has no rollup field and no rollup note. No documented way to create a rollup through the API.
- Plan: try the API in step 3. If it refuses, the rollups listed in `generated/property_definitions.json` (`kind: "rollup"`) must be created in the UI.
- Design choice that helps: the formulas use only sum, min and max rollups with no filters. Line-level helper fields (for example `nb_line_term_lo`, which is 1000000 on one-time lines) make filters unnecessary.

## Assumptions the generated formulas make (to verify with the live API)

Verify first: item 1 below. It decides whether the fail-closed behaviour holds at all.

1. In a condition, a blank value counts as false (the `else` branch runs). The offline simulator assumes this. The notes above also say a blank number input can blank a whole equation. The two statements conflict until tested. If blanks do blank the result, wrap each input so a blank becomes an explicit value, and treat a blank Required approver (`nb_required_approver`) as deal desk in the workflow.
2. The API grammar accepts `round_nearest(x, 2)`, `round_down(x, 0)` and `is_present(x)`. If not, rounding needs another form.
3. Quotes and line items accept calculation properties.
4. HubSpot's `round_nearest` rounds halves up. HubSpot works in floating point, so an exact half such as 10.005 may land on either side. The Python engine uses exact decimals.

## Probe plan, 2026-12-01 (written before step 2 runs)

What discover showed first (read from the sandbox, files in `discovery/`):

- The account is `DEVELOPER_TEST`, portal 000000000, data hosting eu1. The API does not report hubs or tiers. The only reply of that kind is `accountType`.
- Quotes have 209 properties and line items have 140. Neither has custom properties. Neither has an `nb_` property or a `nb_approval` group.
- HubSpot's own calculated properties exist on both objects (11 on quotes, 32 on line items). Their `calculationFormula` text shows grammar that the API itself uses: `if ... then ... elseif ... else ... endif`, `round_nearest(x, n)`, `round_up`, `is_present`, `min`, `equals`, `string(x)`, `bool(x)`. `round_down` and `max` are not used by any built-in formula.
- Built-in rollups report `fieldType: calculation_rollup`. Their definitions show no rollup settings (no source object, no aggregation), so the create shape cannot be read from the API.
- Standard properties used by the mapping all exist: `hs_title`, `hs_currency` on quotes; `name`, `price`, `quantity`, `hs_discount_percentage`, `recurringbillingfrequency` on line items.
- The account has no quotes, line items, deals or products.

What the probe will create (all names start with `nb_probe_`, all in group `nb_approval`):

- The group `nb_approval` on quotes and on line items.
- Line items: three inputs (number, checkbox, select) and about 15 calculated properties, each testing one construct from the real formulas: arithmetic, `if`/`elseif`/`else`/`endif`, `round_nearest`, `round_down`, `is_present`, `bool()`, `string()` with `=`, a calculation that reads another calculation, a native property reference, and four blank-input cases.
- Quotes: one number input and about 6 calculated properties (arithmetic, blank conditions, nested `if`, rounding).
- Rollups: up to three create attempts with different request shapes. Only the error texts are kept if all fail. No other route is tried.
- Records: two NB-TEST quotes and two NB-TEST line items (one blank input, one set), to read back how a blank input behaves in a condition. This is assumption 1 below.
- At the end every `nb_probe_*` property that the run created is archived. NB-TEST probe records stay and are counted in the report.

Why: 56 properties are about to be created. A grammar or shape error found now costs one probe, not a half-built schema.

## Probe plan, round 2, 2026-12-01 (written before the second probe run)

Round 1 (run 46662368333, `results/probe_results_run1.json`) showed three things:

- Every `if` formula with an `else` failed with `Unable to parse calculation formula ... (ParserException)`. The column in each error points at the final `endif`. HubSpot's own formulas end an `if ... else ...` without `endif`. Only an `if` with no `else` ends with `endif` (for example `hs_is_parent`).
- The `fieldType` enum refuses `calculation_rollup`. No request body can get past that check.
- Arithmetic, `round_nearest`, `round_down`, `max`, a calculation that reads another calculation, a checkbox with options and a select with options were accepted.

Round 2 creates new probes (names `nb_probe_v2_*`, because the round 1 names were archived) to test:

- the `if` forms without `endif`: plain, `elseif` chain, nested with parentheses, nested without parentheses, and one `if` with no `else` and `endif`;
- `=` and `equals` on text;
- the blank-input cases that round 1 could not reach: `>`, `<`, `and`, `or`, `=`, `!=`, `is_present`, and the wrapper `(if is_present(x) then x else 0) + 1`;
- the same cases with the value 0, to show 0 and blank apart.

Records: three NB-TEST probe quotes and three NB-TEST probe line items (blank, 7, 0). The two records from round 1 are reused and updated. No rollup attempts are repeated.

## Probe plan, round 3, 2026-12-01 (written before the third probe run)

Round 2 (run 46663411433, `results/probe_results_run2.json`) showed that every `if` form without `endif` parses, with `=` and `equals`, nested `if` with and without parentheses, `!=`, `and`, `or`, `not`, and the wrapper `(if is_present(x) then x else 0) + 1`. It also gave a first blank reading: on the blank quote, `if x > 5 then 'big' else 'else_branch'` returned null, and `if not is_present(x) then 'blank' else 'set'` returned `blank`. The blank line item was never recalculated, so line items have no blank reading yet.

Round 3 creates new probes (`nb_probe_v3_*`) and two new NB-TEST probe quotes and line items (blank and 7), created after the properties exist so that HubSpot calculates them on create. It tests, with a blank input: a bare comparison, a comparison behind an `is_present` guard (both operand orders), `or` and `and` with a blank side, and the wrapper forms. Why: the fail-closed design in the generated formulas relies on `not is_present(x) or x <= 0` giving a true result for a blank x. If a blank in any comparison blanks the whole result, the guards would need a different form.

## Probe plan, round 4, 2026-12-01 (written before the fourth probe run)

Round 3 (run 46664138134, `results/probe_results_run3.json`) settled blank numbers. See BUILD_LOG.md. The line formulas also read text (`string(nb_line_kind)`, `string(recurringbillingfrequency)`) and a checkbox (`bool(nb_auto_renew)`), and no round has read a blank one. Round 4 creates `nb_probe_v4_*` properties and three line items (blank, all set, one_time with the checkbox false) and one quote, created after the properties exist. It reads `string()`, `bool()` and `is_present()` on blank inputs, `not` on a blank comparison, `true and blank`, and `hs_currency` on a quote created without a currency. No grammar or rollup attempts are repeated.
