# Build log

One entry per change: what changed, what the run showed, what came next. Failures are kept.

## Step 0: ping

- Changed: added `.github/workflows/hubspot-sandbox.yml`, `client.py` (token read, account check, retries), `run.py` and `run_request.yaml` (`ping` only).
- Safety built in: the first call is GET /account-info/v3/details. The scripts stop unless portal ID is 000000000 and the account type is a developer test account. Writes are refused until that check passes.
- Run 1 (46505487623): FAILED before any HubSpot call. `ModuleNotFoundError: No module named 'requests'`. The CI requirements file did not list `requests`. The step env line showed `HUBSPOT_TOKEN:` empty, a first hint that the secret may be missing, but the token check had not run yet.
- Next: add `requests` to requirements.txt and re-run ping.
- Run 2 (46505621260): FAILED as designed. Output: `Steps requested: ['ping']`, then `STOP: HUBSPOT_TOKEN is not set`, exit code 2. The job env showed `HUBSPOT_TOKEN:` empty. So the repository secret `HUBSPOT_TOKEN` does not exist, or it is empty, or it is not visible to this workflow. No HubSpot call was made, so the portal check never ran.
- I could not confirm from the outside: `gh secret list` is blocked in this environment (HTTP 403 from the proxy).
- Decision: STOP all HubSpot work, as the brief says. No retry loop. `run_request.yaml` is now `steps: []` and `run.py` does nothing (and does not contact HubSpot) when it is empty, so later pushes do not cause failing runs.
- Next: finish the offline parts (formula generator and tests, docs notes). Steps 1 to 5 (discover, create properties, seed data, compare) are NOT done and need the secret first.

## Step 2: formula generator (offline, done while HubSpot work is stopped)

- Changed: `render_formulas.py` (policy YAML to property definitions with formulas, writes `generated/property_definitions.json`, `--check` flag), `formula_eval.py` (a small interpreter for the generated formula dialect), `quote_mapping.py` (engine quote to HubSpot raw values and back), `tests/test_hubspot_formulas.py` (12 tests, in the normal pytest suite), `NOTES.md` (what HubSpot's docs say), `teardown.py` (written, NOT run). `pytest.ini` now also puts `hubspot/` on the import path.
- Result: 50 properties defined. Line items: 4 custom inputs plus 12 calculated. Quotes: 2 custom inputs, 9 rollups (sum, min, max, no filters) and 25 calculated, ending in `nb_required_approver` and `nb_route_outcome`.
- Test run: all pass. The formulas, run in the simulator, give the same outcome, required approver, annual list, annual net and effective discount as the Python engine on all 8 example quotes and on every one of 60,630 representable quotes in the full exhaustive grid (one-off run, 0 mismatches). The pytest suite runs a sampled slice plus every policy-edge quote from the rules grid.
- Two things found while doing this:
  1. First big run showed 1 mismatch. It was the test's own filter (`1 == True` in Python made an integer pass as a checkbox value), not a formula bug. Fixed the filter.
  2. A deliberate bug (`<= 10` changed to `< 10` in the discount formula) is not caught by the thin random slice but is caught by the edge test. So both tests stay.
- Not proven: that HubSpot accepts this syntax, that quotes and line items accept calculated properties, that rollups can be created through the API, and how HubSpot rounds an exact half (it works in floating point; the engine uses exact decimals). These need the live account.
- Not done: steps 1 (discover), 3 (create properties), 4 (seed data), 5 (compare). No `step_*.py` or `compare.py` was written, because untested code against a live API that I could not reach would be guesses. To resume: add the `HUBSPOT_TOKEN` secret, put `ping` in `run_request.yaml`, push.

## Note, 2026-11-30: numbers above are stale

The Step 2 entry gives the numbers as they were when it was written. They changed after the review fixes (see CHANGELOG.md, sections A1 to A5). Current numbers, counted on this branch:

- Property definitions: 56 (entries in `generated/property_definitions.json`), not 50.
- Example quotes: 9 files in `examples/quotes`, not 8.
- Tests in `tests/test_hubspot_formulas.py`: 13, not 12.
- Representable quotes in the full exhaustive grid: 63,954, not 60,630. No script reports this number. It was counted by filtering the 65,772-quote grid with the `representable` function in `tests/test_hubspot_formulas.py`. The same figure is in CHANGELOG.md, section A3.

Nothing was created in HubSpot after this entry. The live build is still not done.

## Step 0 retry, 2026-12-01: ping

- Changed: `run_request.yaml` set to `[ping]` after the owner reported the secret exists.
- Run 46661271728: SUCCESS. Log lines: `Account check: portalId=000000000 accountType=DEVELOPER_TEST dataHostingLocation=eu1`, `ping ok: token present, portal check passed`. The step env showed `HUBSPOT_TOKEN: ***`.
- Next: step 1, discover (read only).

## Step 1: discover (first run, files lost)

- Changed: `step_discover.py` (read only: GETs, plus POST to the search endpoint to count records). Saves to `hubspot/discovery/`. User IDs are stripped from property definitions.
- Run 46661612070: the step SUCCEEDED. Log: `quotes properties: 209 calculated: 11 custom: 0 groups: 6` and `line_items properties: 140 calculated: 32 custom: 0 groups: 8`. All 7 standard properties that the mapping relies on exist (`hs_title`, `hs_currency` on quotes; `name`, `price`, `quantity`, `hs_discount_percentage`, `recurringbillingfrequency` on line items).
- Failure: the commit-back step printed `No result files to commit`, so the discovery files never reached the branch. Cause: `git add` was given three paths, two of which (`results`, `state`) did not exist yet. Git then adds nothing and fails, and `2>/dev/null || true` hid the error. This is a bug in `hubspot-sandbox.yml` from the earlier build, never exercised before because no step had written files.
- Fix: the workflow now adds each of the three directories separately and only if it exists. The workflow file is outside `hubspot/**`, so the fix alone does not trigger a run. A small change in `hubspot/` re-triggers discover.
- Next: re-run discover, read the files.

## Step 1: discover (second run)

- Run 46661825118: SUCCESS, and this time the commit-back step pushed the files. Read from `discovery/`:
  - Account: `accountType: DEVELOPER_TEST`, portal 000000000, hosting eu1, company currency USD. The API returns no hub or tier fields. Tier hint endpoints: `/crm/v3/schemas` 200, `/automation/v4/flows` 200, `/crm/v3/pipelines/quotes` 400, `/business-units/v3/business-units/user/0` 403.
  - The account holds 0 quotes, 0 line items, 0 deals, 0 products.
  - Quotes: 209 properties, 11 calculated, 0 custom, 6 groups. Line items: 140 properties, 32 calculated, 0 custom, 8 groups. No `nb_` property and no `nb_approval` group on either.
  - Existing calculated properties are HubSpot's own. Their `calculationFormula` text uses `if ... then ... elseif ... else ... endif`, `round_nearest(x, n)`, `round_up`, `is_present`, `min`, `equals`, `string()` and `bool()`. No built-in formula uses `round_down` or `max`.
  - Fields on a calculated definition: `fieldType: calculation_equation`, `calculated: true`, `calculationFormula`, `type`, `groupName`. Built-in rollups have `fieldType: calculation_rollup` and `calculated: false`, with no rollup settings in the reply.
  - All 7 standard properties that the mapping uses exist.
- Next: step 2, probe. Plan is in NOTES.md ("Probe plan, 2026-12-01").

## Step 2: probe, round 1

- Changed: `step_probe.py`, `client.attempt()` (returns status and body without raising; still needs the account check for writes).
- Run 46662368333: SUCCESS as a job (the step records errors, it does not fail on them). Full requests and replies in `results/probe_results_run1.json`.
- Created: group `nb_approval` on quotes (201) and on line items (201). 12 probe properties accepted (201). 12 formulas and 3 rollup attempts refused (400).
- Accepted: number inputs, a bool checkbox with `options` Yes/No, a select with `options` as label/value objects, `x * 2`, `x + 1`, `round_nearest(x / 3, 2)`, `round_down(x / 3, 0)`, `max(x, 3)`, and a calculation reading another calculation (`c_mul + 1`). Calculation properties are accepted on both quotes and line items (assumption 3 holds).
- Values read back after create (set7 record, input 7): `c_mul` 14, `c_add` 8, `c_chain` 15, `c_max` 7, `c_round` 2.33, `c_rdown` 2 on line items; `c_mul` 14, `c_round` 2.33 on quotes. So `round_down` and `round_nearest` work in the API grammar (assumption 2, partly).
- Blank record (input empty): `c_add`, `c_chain`, `c_max`, `c_mul`, `c_round`, `c_rdown` were all `null`. A blank number input blanks arithmetic, `max` and rounding.
- Refused, exact text: `Unable to parse calculation formula in line 1 and column 45 (ParserException)` for `if is_present(nb_probe_li_in) then 1 else 0 endif`. Column 45 is the `endif`. Same pattern in 10 other formulas. For the nested formula the error was at column 139, the `else` after an inner `endif`: the inner `endif` was taken as closing the outer `if`.
- Rollups, exact text, same for all three body shapes: `Invalid input JSON on line 1, column 91: Enum type must be one of: [calculation_equation, checkbox, phonenumber, number, textarea, booleancheckbox, file, text, date, html, select, radio]`. Rollups cannot be created through the properties API.
- The blank-in-condition test did not run, because the condition formulas did not parse. Assumption 1 is still open.
- All 12 probe properties were archived (204 each). The two NB-TEST probe quotes and two probe line items stay (no deletes allowed).
- Next: round 2 of the probe with the `endif`-free forms. This is the first failure of this kind and its cause is understood, so one more round is within the rules.

## Step 2: probe, round 2

- Changed: the formulas now end without `endif` after an `else`. New names (`nb_probe_v2_*`), three NB-TEST probe records each (blank, 7, 0), the two round 1 records reused through PATCH.
- Run 46663411433: SUCCESS. Files: `results/probe_results_run2.json` (round 1 file renamed to `probe_results_run1.json`). All 28 properties created (201). All 28 archived (204). Groups returned 409 `GROUP_EXISTS`, as expected.
- Grammar accepted by the API, each with a value read back: `if c then a else b`; `elseif` chain; `=` and `equals` on text via `string(x)`; `bool(x)`; `!=`; `and`; `or`; `not`; `is_present`; nested `if` with parentheses and without; `(if is_present(x) then x else 0) + 1`; `if c then a endif` (no else; false gives null).
- Readings, input 7: `if x > 5` gives `big`; `=` and `equals` both give 1; `bool(flag)` gives 1; wrapper gives 8. Input 0: `x = 0` gives `zero`; `x != 0` gives `zero_or_blank`; `is_present(0)` is true (`set`); wrapper gives 1. So 0 and blank are different to `is_present`.
- Quote, blank input: `not is_present(x)` gave `blank`. `if x > 5 then 'big' else 'else_branch'` gave null, not the else branch. The nested formula gave null. `round_nearest(x / 3, 2)` gave null.
- Quote, input 0: `round_nearest(0 / 3, 2)` gave `0.00`, a string with two decimals.
- Line items, blank record: every calculation was null, including `is_present` ones that should give 0 or `blank`. This record was a reused one and was never recalculated, so it says nothing about line item behaviour. Not a result.
- Line item `c_freq` (`string(recurringbillingfrequency) = 'monthly'`) read null on the set7 record and 1 on the zero record. Both had frequency `monthly`. A lag on the set7 record is the likely cause; not verified.
- Next: round 3, fresh records, to read blank behaviour on line items and the guard forms on both objects.

## Step 2: probe, round 3

- Run 46664138134: SUCCESS. File `results/probe_results_run3.json`. 25 properties created, 25 archived (204). Two NB-TEST probe quotes and two probe line items created after the properties existed, so HubSpot calculated them on create.
- What a blank number input does (blank record; set record has input 7):
  - `if x > 5 then 'big' else 'else_branch'`: null. A blank comparison makes the whole `if` blank. The else branch does NOT run. Assumption 1 is wrong for a bare comparison.
  - `is_present(x)` and `not is_present(x)` give true or false for a blank. A blank is not present. 0 is present (round 2).
  - Evaluation runs left to right. `is_present(x) and x > 5` gave `other` (false and blank is false). `x > 5 and is_present(x)` gave null (blank on the left). `not is_present(x) or x <= 0` gave `bad`. `x <= 0 or not is_present(x)` gave null.
  - Set record with the second input blank: `x > 5 or y > 5` gave `T`; `y > 5 or x > 5` gave null; `x < 5 and y > 5` gave `F`; `x < 5 or y > 5` gave null. So true-or-blank is true, false-and-blank is false, and a blank on the left or a decided-wrong left side gives null.
  - Wrapper forms work: `(if is_present(x) then x else 0) + 1` gave 1 on blank and 8 on 7. `if (if is_present(x) then x else 0) > 5 then 'big' else 'small'` gave `small` on blank.
  - `if is_present(x) then (if x > 5 then ... else ...) else 'blank_guard'` gave `blank_guard` on blank.
  - Same results on quotes and line items.
- Consequence: the generated formulas must put an `is_present` check before every comparison in an `and` or `or` chain, or wrap each input. The simulator treated a blank condition as false, which is not what HubSpot does. See step 3.
- Not read yet: `string()`, `bool()` and `is_present()` on blank text and checkbox inputs. Round 4.

## Step 2: probe, round 4

- Run 46664544142: SUCCESS. File `results/probe_results_run4.json`. 22 properties created, 22 archived (204). Three NB-TEST probe line items (blank, all set, one_time with the checkbox false) and one probe quote, created after the properties existed.
- Blank select, text and checkbox inputs:
  - `string(kind) = 'recurring'` gave null on the blank record. `string(kind) != 'recurring'` also null.
  - `bool(flag)` gave null on blank. `not bool(flag)` gave null.
  - `is_present(string(kind))` and `is_present(bool(flag))` work: they gave false on blank and true when set (including `false` for the checkbox).
  - `is_present(kind)`, `is_present(flag)` and `is_present(recurringbillingfrequency)` without the wrapper gave 0 even when a value was set (`recurring`, `true`, `monthly`). So a bare `is_present` on a select or checkbox is always false.
  - `not (x > 5)` with x blank gave null. `x > 0 and y > 5` with y blank gave null (true and blank).
  - A quote created without a currency has a blank `hs_currency`. `string(hs_currency) = 'USD'` gave null; `is_present(hs_currency)` gave 0.
- Next: step 3, change `render_formulas.py` as far as the probes require.

## Step 3: formula changes from the probes

- Two grammar changes, each its own commit and CHANGELOG entry:
  - D1 (commit ca492bb): no `endif` after an `else`; nested `if` in parentheses.
  - D2 (commit 0d58402): blank-safe conditions; `is_present(string(x))` and `is_present(bool(x))`; simulator follows HubSpot's blank rules.
- What the simulator showed: under HubSpot's blank rules the old formulas gave a wrong answer for 31 of 63,954 representable grid quotes (blank kind or billing frequency gave `approval_required`; blank currency or no lines gave a blank). After D2: 0 of 63,954. Tests 199 before, 204 after.
- Not changed: the policy numbers, the property count (56), the rollup definitions.
- `run_request.yaml` is `steps: []` for this push, so no HubSpot run is triggered by the formula work.
- Next: step 4, create_properties. Rollups cannot be created through the API (probe round 1), so that step creates the group, the inputs and the line item calculations, and writes `results/ROLLUPS_TO_CREATE_IN_UI.md`. The 27 quote calculations read the rollups, so they cannot exist until the rollups do.

## Step 4: create_properties, first run

- Changed: `step_create_properties.py`, DESIGN.md section 8 (amendment written before the run). The step creates in dependency order, creates a calculation only when every `nb_` property it reads exists, never creates rollups, and writes `state/properties.json`, `results/create_properties.json` and `results/ROLLUPS_TO_CREATE_IN_UI.md`.
- Run 46667609333: the step finished, with one refusal. Created (201): 4 line item inputs, 2 quote inputs, 13 line item calculations, and 5 quote calculations (`nb_rule_payment_terms`, `nb_fix_no_payment_terms`, `nb_fix_quote_discount`, `nb_dd_currency`, `nb_dd_payment_too_long`). Result in the log: `line_items calculated: 13 of 13`, `line_items input: 4 of 4`, `quotes calculated: 5 of 27`, `quotes input: 2 of 2`, `quotes rollup: 0 of 10`.
- Refused, exact text: `create quotes.nb_rank_payment_terms -> Sub-expression output type: String is not compatible with input type: BigDecimal` (propertiesErrorCode PROPERTY_INVALID). Cause: the formula compared the text calculation `nb_rule_payment_terms` by its bare name. Fixed in CHANGELOG D3 (`string(...)`).
- Accepted by the API on this run: all 13 line item formulas (longest 692 characters, `nb_line_bad`) and 5 quote formulas, including the `is_present(string(x))` guards, parenthesised nested `if` and `elseif` chains. The other 21 quote calculations were not tried: they read rollups that do not exist.
- Next: run the step again with the corrected formulas. It is idempotent: existing properties are checked and left alone.

## Step 4: create_properties, runs 2 and 3

- Run 46667892996 (after CHANGELOG D3): `nb_rank_payment_terms` created (201). Result: `line_items calculated: 13 of 13`, `quotes calculated: 6 of 27`, `quotes input: 2 of 2`, `quotes rollup: 0 of 10`, `blocked quote calculations: 21`, `failures: none`.
- A problem with the step, not with HubSpot: the same run reported 15 properties as `updated (calculationFormula)` although the formulas had not changed. Cause, read from run 3 (`results/create_properties.json`, `sent_formula` and `stored_formula`): HubSpot stores `=` as `equals`. Sent: `... string(nb_line_kind) = 'recurring' ...`. Stored: `... string(nb_line_kind) equals 'recurring' ...`. So the exact text never matches for a formula that has `=`. The update itself is harmless (HTTP 200).
- Fix: the state file keeps a hash of the formula last sent for each property (`sent_formula_sha` in `state/properties.json`). A formula whose hash has not changed counts as unchanged.
- Run 46668171809 (run 3): 15 updates, 10 unchanged, which wrote the hashes. Run 4 (next) is the idempotency check: every property should read `unchanged`.

## Step 4: create_properties, run 4 (idempotency check)

- Run 46668361387: SUCCESS. `results/create_properties.json`: 0 creates, 0 updates, 25 unchanged. Safe to run twice.
- State after this run (`state/properties.json`): group `nb_approval` on quotes and line items. Line items: 4 inputs and 13 calculations. Quotes: 2 inputs and 6 calculations (`nb_rule_payment_terms`, `nb_rank_payment_terms`, `nb_fix_no_payment_terms`, `nb_fix_quote_discount`, `nb_dd_currency`, `nb_dd_payment_too_long`). Rollups: 0 of 10. 25 of 56 properties exist.
- Why it stops here: the 10 rollups cannot be created through the API (probe round 1). 21 quote calculations read them, directly or through another calculation, so they were not sent. `results/ROLLUPS_TO_CREATE_IN_UI.md` lists each rollup with object, internal name, label, aggregation, source object and source property. No other route was tried, as the brief says.
- Records in the account, counted from the probe logs: 6 NB-TEST probe quotes and 8 NB-TEST probe line items (all with `NB-TEST` in the name, no approval inputs, not archived because deletes are not allowed). A final read-only discover run checks the counts. Steps 5 (seed) and 6 (compare) were not started: they need the quote calculations.
- To resume: someone creates the 10 rollups in the UI, then a push with `steps: [create_properties]` creates the 21 quote calculations, then `seed`, then `compare`. The seed and compare steps are not written yet.
- `run_request.yaml` is `steps: []`.

## Final state, 2026-12-01

- Tests: 205 passed. `render_formulas.py --check`: up to date. Exhaustive engine check: 0 mismatches.
- Not done: step 5 (seed), step 6 (compare). No `step_seed.py` or `step_compare.py` exists. No test quotes with line items from `examples/quotes` exist in HubSpot. No `COMPARE.md`.
- Done: steps 0 to 4 as far as the API allows.
- Final read-only discover run 46668794808 (`discovery/account.json`, `discovery/properties_summary.json`): quotes 6, line items 8, products 0, deals 0. `nb_` properties: 17 on line items, 8 on quotes. Group `nb_approval` present on both. No `nb_probe_*` property is listed. This matches the counts above.
