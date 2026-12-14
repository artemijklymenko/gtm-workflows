# Build log

One entry per change: what changed, what the run showed, what came next. Failures are kept.

## Step 0: ping

- Changed: added `.github/workflows/hubspot-sandbox.yml`, `client.py` (token read, account check, retries), `run.py` and `run_request.yaml` (`ping` only).
- Safety built in: the first call is GET /account-info/v3/details. The scripts stop unless the account is the developer test account (at the time: a fixed account ID in `client.py` plus a developer test account type; see the 2026-12-03 entry on the change to a secret). Writes are refused until that check passes.
- Run 1 (46505487623): FAILED before any HubSpot call. `ModuleNotFoundError: No module named 'requests'`. The CI requirements file did not list `requests`. The step env line showed `HUBSPOT_TOKEN:` empty, a first hint that the secret may be missing, but the token check had not run yet.
- Next: add `requests` to requirements.txt and re-run ping.
- Run 2 (46505621260): FAILED as designed. Output: `Steps requested: ['ping']`, then `STOP: HUBSPOT_TOKEN is not set`, exit code 2. The job env showed `HUBSPOT_TOKEN:` empty. So the repository secret `HUBSPOT_TOKEN` does not exist, or it is empty, or it is not visible to this workflow. No HubSpot call was made, so the portal check never ran.
- Could not be confirmed from the outside: `gh secret list` is blocked in this environment (HTTP 403 from the proxy).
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
- Not done: steps 1 (discover), 3 (create properties), 4 (seed data), 5 (compare). No `step_*.py` or `step_compare.py` was written, because untested code against a live API that could not be reached would be guesses. To resume: add the `HUBSPOT_TOKEN` secret, put `ping` in `run_request.yaml`, push.

## Note, 2026-11-30: numbers above are stale

The Step 2 entry gives the numbers as they were when it was written. They changed after the review fixes (see notes/CHANGELOG.md, sections A1 to A5). Current numbers, counted on this branch:

- Property definitions: 56 (entries in `generated/property_definitions.json`), not 50.
- Example quotes: 9 files in `examples/quotes`, not 8.
- Tests in `tests/test_hubspot_formulas.py`: 13, not 12.
- Representable quotes in the full exhaustive grid: 63,954, not 60,630. No script reports this number. It was counted by filtering the 65,772-quote grid with the `representable` function in `tests/test_hubspot_formulas.py`. The same figure is in notes/CHANGELOG.md, section A3.

Nothing was created in HubSpot after this entry. The live build is still not done.

## Step 0 retry, 2026-12-01: ping

- Changed: `run_request.yaml` set to `[ping]` after the owner reported the secret exists.
- Run 46661271728: SUCCESS. Log lines: `Account check: portalId=<account ID> accountType=DEVELOPER_TEST dataHostingLocation=eu1`, `ping ok: token present, portal check passed`. The step env showed `HUBSPOT_TOKEN: ***`.
- Next: step 1, discover (read only).

## Step 1: discover (first run, files lost)

- Changed: `step_discover.py` (read only: GETs, plus POST to the search endpoint to count records). Saves to `hubspot/discovery/`. User IDs are stripped from property definitions.
- Run 46661612070: the step SUCCEEDED. Log: `quotes properties: 209 calculated: 11 custom: 0 groups: 6` and `line_items properties: 140 calculated: 32 custom: 0 groups: 8`. All 7 standard properties that the mapping relies on exist (`hs_title`, `hs_currency` on quotes; `name`, `price`, `quantity`, `hs_discount_percentage`, `recurringbillingfrequency` on line items).
- Failure: the commit-back step printed `No result files to commit`, so the discovery files never reached the branch. Cause: `git add` was given three paths, two of which (`results`, `state`) did not exist yet. Git then adds nothing and fails, and `2>/dev/null || true` hid the error. This is a bug in `hubspot-sandbox.yml` from the earlier build, never exercised before because no step had written files.
- Fix: the workflow now adds each of the three directories separately and only if it exists. The workflow file is outside `hubspot/**`, so the fix alone does not trigger a run. A small change in `hubspot/` re-triggers discover.
- Next: re-run discover, read the files.

## Step 1: discover (second run)

- Run 46661825118: SUCCESS, and this time the commit-back step pushed the files. Read from `discovery/`:
  - Account: `accountType: DEVELOPER_TEST`, hosting eu1, company currency USD. The API returns no hub or tier fields. Tier hint endpoints: `/crm/v3/schemas` 200, `/automation/v4/flows` 200, `/crm/v3/pipelines/quotes` 400, `/business-units/v3/business-units/user/0` 403.
  - The account holds 0 quotes, 0 line items, 0 deals, 0 products.
  - Quotes: 209 properties, 11 calculated, 0 custom, 6 groups. Line items: 140 properties, 32 calculated, 0 custom, 8 groups. No `nb_` property and no group of this build on either.
  - Existing calculated properties are HubSpot's own. Their `calculationFormula` text uses `if ... then ... elseif ... else ... endif`, `round_nearest(x, n)`, `round_up`, `is_present`, `min`, `equals`, `string()` and `bool()`. No built-in formula uses `round_down` or `max`.
  - Fields on a calculated definition: `fieldType: calculation_equation`, `calculated: true`, `calculationFormula`, `type`, `groupName`. Built-in rollups have `fieldType: calculation_rollup` and `calculated: false`, with no rollup settings in the reply.
  - All 7 standard properties that the mapping uses exist.
- Next: step 2, probe. Plan is in NOTES.md ("Probe plan, 2026-12-01").

## Step 2: probe, round 1

- Changed: `step_probe.py`, `client.attempt()` (returns status and body without raising; still needs the account check for writes).
- Run 46662368333: SUCCESS as a job (the step records errors, it does not fail on them). Full requests and replies in `results/probe_results_run1.json` (file removed later; the findings are summarised in this log).
- Created: the build's property group (under its earlier name; renamed `nb_approval` on 2026-12-03) on quotes (201) and on line items (201). 12 probe properties accepted (201). 12 formulas and 3 rollup attempts refused (400).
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
- Run 46663411433: SUCCESS. Files: `results/probe_results_run2.json` (file removed later; the findings are summarised in this log) (round 1 file renamed to `probe_results_run1.json`). All 28 properties created (201). All 28 archived (204). Groups returned 409 `GROUP_EXISTS`, as expected.
- Grammar accepted by the API, each with a value read back: `if c then a else b`; `elseif` chain; `=` and `equals` on text via `string(x)`; `bool(x)`; `!=`; `and`; `or`; `not`; `is_present`; nested `if` with parentheses and without; `(if is_present(x) then x else 0) + 1`; `if c then a endif` (no else; false gives null).
- Readings, input 7: `if x > 5` gives `big`; `=` and `equals` both give 1; `bool(flag)` gives 1; wrapper gives 8. Input 0: `x = 0` gives `zero`; `x != 0` gives `zero_or_blank`; `is_present(0)` is true (`set`); wrapper gives 1. So 0 and blank are different to `is_present`.
- Quote, blank input: `not is_present(x)` gave `blank`. `if x > 5 then 'big' else 'else_branch'` gave null, not the else branch. The nested formula gave null. `round_nearest(x / 3, 2)` gave null.
- Quote, input 0: `round_nearest(0 / 3, 2)` gave `0.00`, a string with two decimals.
- Line items, blank record: every calculation was null, including `is_present` ones that should give 0 or `blank`. This record was a reused one and was never recalculated, so it says nothing about line item behaviour. Not a result.
- Line item `c_freq` (`string(recurringbillingfrequency) = 'monthly'`) read null on the set7 record and 1 on the zero record. Both had frequency `monthly`. A lag on the set7 record is the likely cause; not verified.
- Next: round 3, fresh records, to read blank behaviour on line items and the guard forms on both objects.

## Step 2: probe, round 3

- Run 46664138134: SUCCESS. File `results/probe_results_run3.json` (file removed later; the findings are summarised in this log). 25 properties created, 25 archived (204). Two NB-TEST probe quotes and two probe line items created after the properties existed, so HubSpot calculated them on create.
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

- Run 46664544142: SUCCESS. File `results/probe_results_run4.json` (file removed later; the findings are summarised in this log). 22 properties created, 22 archived (204). Three NB-TEST probe line items (blank, all set, one_time with the checkbox false) and one probe quote, created after the properties existed.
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
- State after this run (`state/properties.json`): the build's property group (earlier name) on quotes and line items. Line items: 4 inputs and 13 calculations. Quotes: 2 inputs and 6 calculations (`nb_rule_payment_terms`, `nb_rank_payment_terms`, `nb_fix_no_payment_terms`, `nb_fix_quote_discount`, `nb_dd_currency`, `nb_dd_payment_too_long`). Rollups: 0 of 10. 25 of 56 properties exist.
- Why it stops here: the 10 rollups cannot be created through the API (probe round 1). 21 quote calculations read them, directly or through another calculation, so they were not sent. `results/ROLLUPS_TO_CREATE_IN_UI.md` lists each rollup with object, internal name, label, aggregation, source object and source property. No other route was tried, as the brief says.
- Records in the account, counted from the probe logs: 6 NB-TEST probe quotes and 8 NB-TEST probe line items (all with `NB-TEST` in the name, no approval inputs, not archived because deletes are not allowed). A final read-only discover run checks the counts. Steps 5 (seed) and 6 (compare) were not started: they need the quote calculations.
- To resume: someone creates the 10 rollups in the UI, then a push with `steps: [create_properties]` creates the 21 quote calculations, then `seed`, then `compare`. The seed and compare steps are not written yet.
- `run_request.yaml` is `steps: []`.

## Final state, 2026-12-01

- Tests: 205 passed. `render_formulas.py --check`: up to date. Exhaustive engine check: 0 mismatches.
- Not done: step 5 (seed), step 6 (compare). No `step_seed.py` or `step_compare.py` exists. No test quotes with line items from `examples/quotes` exist in HubSpot. No `COMPARE.md`.
- Done: steps 0 to 4 as far as the API allows.
- Final read-only discover run 46668794808 (`discovery/account.json`, `discovery/properties_summary.json`): quotes 6, line items 8, products 0, deals 0. `nb_` properties: 17 on line items, 8 on quotes. The build's property group (earlier name) present on both. No `nb_probe_*` property is listed. This matches the counts above.

## Steps 5 and 6: seed and compare, written NOT run (2026-12-01)

- Changed: `step_seed.py`, `step_compare.py`, `seed_cases.py`, `seed_cases.yaml`; `run.py` also puts the project folder on the import path so compare can import the routing engine. DESIGN.md section 8 has a dated amendment, committed before the code. Tests: `tests/test_seed_cases.py`, `tests/test_seed_step.py`, `tests/test_compare_step.py`, with an in-memory fake client in `tests/fake_hubspot.py` (it runs the simulator to fill calculated values and raises on PATCH and DELETE). The `representable` rule moved from the formula tests to `seed_cases.py`; the formula tests import it from there.
- Not run. `run_request.yaml` is `steps: []`. Nothing here has contacted HubSpot.
- Seed: 47 cases (9 example, 4 discount_band_edge, 12 discount_tier_edge, 12 term_edge, 4 payment_edge, 2 precheck_fix, 3 precheck_deal_desk, 1 one_time_credit), 90 line items. It stops before creating anything unless all 56 properties exist, because a record made before its calculations exist is not calculated later. It sets `hs_currency`, never updates or deletes, and a second run creates nothing.
- Compare: GET only. FULL mode needs the five quote values; otherwise LINE-ONLY, stated in the first line of `results/COMPARE.md`. Up to 6 reads, 15 seconds apart. Still blank is "not calculated", separate from "mismatch". Tolerance is half the rounding step (0.005) on annual list, annual net, effective discount and the two line annual values, exact on everything else.
- Tests: 206 passed before, 269 after. `render_formulas.py --check` up to date. Exhaustive engine check: 0 mismatches.
- Premise to correct: the probe files show request shapes for quotes and line items, not for associations. No probe associated anything. The association call (`PUT /crm/v4/objects/line_items/{id}/associations/default/quotes/{quote id}`) and a quote with `hs_currency` `EUR` are unproven. The first run of seed is their test. The step stops on the first association failure and after two failed cases in a row.

### Review of the 21 waiting quote formulas (read only, against the grammar the probes proved)

Read: `results/create_properties.json`, `generated/property_definitions.json`, `state/properties.json`, probe runs 1 to 4.

Found and fixed (CHANGELOG D4): `nb_dd_unreadable` did not list `nb_ru_missing_term_lines`, so a blank rollup there could leave a Sales Manager quote at `approval_required`.

Checked and fine against the proven grammar:
- No `endif` anywhere, nested `if` always in parentheses, every text calculation read through `string()`, `is_present` only on numbers or wrapped text, every comparison on a possibly blank value behind its own `is_present` or a wrapper. Each is also pinned by a test.
- With each rollup blank on its own, and with all ten blank, every example quote ends at `fix_and_resubmit` or `deal_desk` (new test).
- Every `if` chain ends in an `else`, so none can return blank from a false condition. Every addend of `nb_dd_total` and `nb_fix_total` is non-blank when its inputs are.

Suspected, not proven (open points, none can be settled offline):
1. Length. `nb_fix_messages` is 1,343 characters and `nb_rule_term` is 1,279. The longest formula HubSpot accepted is 692 (`nb_line_bad`). No limit is documented in the files read. If one is refused, the error text will be in `results/create_properties.json`. `nb_fix_messages` is informational: nothing reads it, so a refusal blocks nothing else. `nb_rule_term` is read by `nb_rank_term`, `nb_dd_term_not_covered` and, through them, the approver, so a refusal there would block the end of the chain. `nb_rule_term` has 17 `if` words (7 `elseif` branches, each with a parenthesised wrapper).
2. `max` with three arguments (`nb_required_rank`). Only `max(x, 3)` with two arguments was accepted. Nested two-argument `max` would use only proven grammar.
3. A parenthesised `if` as a function argument, `round_nearest((if is_present(...) then ... else 0), 2)` in `nb_annual_list` and `nb_annual_net`. The probes accepted a parenthesised `if` as an operand (`(if ...) + 1`, `if (if ...) > 5 ...`) and the accepted line formulas use one inside arithmetic, but not as a function argument.
4. Parenthesised `if` as the first operand of a comparison with `and` after it, in `nb_rule_term` (`(if is_present(x) then x else 0) >= 12 and ...`). Same family as 3: operand form is proven, this exact chain is not.
5. `elseif` with a blank condition and `max` with a blank argument were never probed (already listed in NOTES.md). The formulas do not rely on either: every `elseif` condition and every `max` argument is non-blank by construction.
6. Rollups. The rollup of a quote with no lines (blank or 0), and whether the UI offers a calculated line item property as a rollup source, are not known. The formulas cope with blank and 0.
7. Exact-half rounding: `round_nearest` works in floating point in HubSpot. Compare reports a one-cent difference as a mismatch, on purpose. No seeded case sits on an exact half.

## Live build, step 1: discover with rollup check (2026-12-01)

- Changed: `step_discover.py` now reads each of the 10 `nb_ru_*` properties (v3 detail and the legacy v2 `named` read), saves `discovery/rollups.json`, and stops if one is missing.
- Run 46681458420: SUCCESS. `rollups expected: 10 found: 10 missing: []`. Each rollup: `type` number, `fieldType` `calculation_rollup`, `calculated` true, the build's property group (earlier name), `numberDisplayHint` `unformatted`, `readOnlyValue` true (v2). Names are exactly the ones in `ROLLUPS_TO_CREATE_IN_UI.md`. The `differs_from_expected=['fieldType']` log text is only the generated JSON saying `number` for a rollup; it is not a fault.
- The log line `unexpected nb_ru or custom rollup names: ['nb_rule_payment_terms']` is a false alarm of the check: that name is a quote calculation that starts with `nb_ru`.
- What the API does NOT show: aggregation (sum, max, min), source object, source property, conditions. Neither the v3 nor the v2 read returns any rollup settings. So the sources picked by label in the UI cannot be confirmed from the definition. They can only be confirmed from values, in compare.
- Meaning of the red outline in the UI: not learned here. The API shows nothing that differs between the 10 rollups (identical key sets, no error field).
- Next: `create_properties`.

## Live build, step 2: create_properties, run 1 (2026-12-01)

- Run 46681662580: SUCCESS, `failures: none`. 21 quote calculations created (201 each): `nb_annual_list`, `nb_annual_net`, `nb_effective_discount_pct`, `nb_rule_discount`, `nb_rule_term`, `nb_rank_discount`, `nb_rank_term`, `nb_required_rank`, `nb_fix_missing_term`, `nb_fix_total`, `nb_fix_messages`, `nb_dd_no_recurring`, `nb_dd_mixed_terms`, `nb_dd_no_list_price`, `nb_dd_one_time_credit`, `nb_dd_zero_list`, `nb_dd_term_not_covered`, `nb_dd_unreadable`, `nb_dd_total`, `nb_required_approver`, `nb_route_outcome`. 25 existing properties were `unchanged`.
- The open points from the earlier entry are settled for the API: it accepted `nb_rule_term` (1,279 characters) and `nb_fix_messages` (1,343 characters), `max` with three arguments in `nb_required_rank`, a parenthesised `if` as a function argument in `nb_annual_list` and `nb_annual_net`, and a parenthesised `if` as the first operand of a comparison chain in `nb_rule_term`. Accepted means the create call returned 201. Whether the values come out right is for compare.
- Result lines: `line_items calculated: 13 of 13`, `quotes calculated: 27 of 27`, `quotes input: 2 of 2`, `quotes rollup: 10 of 10`, `blocked quote calculations: 0`. All 56 of 56 properties exist.
- No formula was refused, so `render_formulas.py` is unchanged.
- Next: run the same step again to show 0 creates and 0 updates.

## Live build, step 2: create_properties, run 2 (idempotency check)

- Run 46681886755: SUCCESS. `results/create_properties.json`: 0 creates, 0 updates, 46 unchanged, plus the 2 group checks. All 56 properties exist (13 + 4 on line items, 27 + 2 + 10 rollups on quotes).
- Next: `seed`. First live use of the line item to quote association call and of a quote with `hs_currency` EUR in a USD account.

## Live build, step 3: seed, run 1 (2026-12-01)

- Run 46682107478: the step ended with an error exit, as designed (2 failed cases in a row). 43 of 47 cases seeded. 83 line items created and associated. 4 cases failed, all for the same reason.
- Association call: WORKED as written. `PUT /crm/v4/objects/line_items/{id}/associations/default/quotes/{quote id}` returned success 83 times, and the read-back of each quote's associations found the lines (a missing line would have raised).
- EUR: WORKED. Quotes were created with `hs_currency` EUR in the USD account with no refusal.
- Refused, exact text, 4 times (prices -15000, -8000, -1000, -11875): `POST /crm/v3/objects/line_items -> 400: Price: '-15000' was not valid (must not be negative)`, `subCategory INVALID_PRICE`. A line item cannot be created with a negative `price`. Failing cases: `ex05-finance-hidden-discount-and-credit`, `ex09-deal-desk-one-time-credit`, `dd-credit-only-zero-list`, `one-time-credit`. All 47 cases were attempted before the stop.
- Left half-made (no deletes allowed). In each of the 4 cases the quote exists. Lines: ex05, ex09 and one-time-credit each have their positive line (L1) created but NOT associated with the quote, because association runs after all lines are created. `dd-credit-only-zero-list` has a quote and no line. None of these 4 quotes can be compared as they stand.
- Next: one probe, `probe_price`: create a line with price 0, update it to a negative price, read it back. If HubSpot accepts the update, seed gets a documented create-then-update path for negative prices. If not, those 4 cases cannot be represented in HubSpot and are reported as such. Nothing about the policy or engine changes.

## Live build, step 3: probe_price and the four credit cases (2026-12-01)

- Run 46683100767: SUCCESS. Created `NB-TEST probe-negative-price` (price 0, no association). Updating `price` to -5 returned 400 `Price: '-5' was not valid (must not be negative)`. Updating to -0.5 returned the same. Read back: price 0. File `results/probe_price.json`. So HubSpot cannot hold a negative line item price on create or update.
- Consequence: 4 of the 47 cases cannot be represented. They are now skipped by `build_cases`, with the reason, in its own commit (CHANGELOG E2). 43 cases remain. The credit rules cannot be tested live with this data model. The policy and engine are not changed.
- Half-made records from seed run 1 stay (no deletes): quotes `NB-TEST ex05-finance-hidden-discount-and-credit`, `NB-TEST ex09-deal-desk-one-time-credit` and `NB-TEST one-time-credit` each with their first line unassociated, and `NB-TEST dd-credit-only-zero-list` with no line. The IDs are in `state/seed.json`; compare ignores them because they are not in the case list.
- Next: run `seed` again. Expected: 0 quotes created, 0 lines created, 0 associations created, 4 skipped.

## Live build, step 3: seed, run 2 (idempotency check)

- Run 46683860775: SUCCESS. 43 cases, 0 quotes created, 0 lines created, 0 associations created (83 existing), 4 skipped, 0 failures. Safe to run twice.
- Account now holds from seed: 43 seeded quotes with 83 associated lines, plus the 4 half-made credit quotes above and 4 loose lines (3 positive lines of the credit cases, 1 probe price line).
- Next: `compare`.

## Live build, step 4: compare, run 1 (2026-12-01)

- Run 46684054610: SUCCESS. `results/COMPARE.md`: Mode FULL, Result PASS. 43 quotes: 43 matched, 0 mismatched, 0 not calculated, 0 other failures. 1,294 values checked, 1,294 matched. Read once (1 of at most 6): every value was already calculated on the first read, so no wait was needed.
- What this proves: the 13 line calculations match the simulator on every line, and the five quote values (approver, outcome, annual list, annual net, effective discount) match the Python engine and the simulator on all 43 quotes, including both sides of every band, tier, term and payment limit.
- What this does NOT prove: compare reads only five quote values, so 8 of the 10 rollups are only checked through their effect on the approver and outcome. It does not show each rollup against its source property, what a rollup gives for a quote with no lines, or whether the red-outlined rollups return values on their own. Not covered either: the four credit cases (not seedable, see above), and any quote with an exact-half rounding case.
- Next: `rollup_check`, a new read-only step that reads all 10 rollup values per quote and checks each against the sum, max or min of its source line property over the associated lines. It also reads the 4 half-made quotes, one of which has no line.

## Live build, step 4: rollup_check (2026-12-01)

- Run 46684665905: SUCCESS. New read-only step. `results/ROLLUP_CHECK.md`: all 10 rollups returned the expected value on all 43 quotes (430 of 430), where expected is sum, max or min of the source line property over the lines HubSpot reports as associated. 0 mismatches, 0 blank. So the source properties picked by label in the UI are right wherever the data can tell them apart.
- Weak spots, stated plainly: the check can only tell a right source from a wrong one when the expected values differ across quotes. Distinct expected values per rollup: annual list 15, annual net 25, recurring lines 3, missing term lines 2, no list price lines 2, no autorenew lines 3, term max 12, term min 12. For `nb_ru_bad_lines` and `nb_ru_one_time_credit_lines` the expected value was 0 on every quote (1 distinct value). A rollup on a wrong property that is also always 0 would pass. These two are NOT proven by the data. `nb_ru_one_time_credit_lines` cannot be proven at all in this account, because a credit line cannot be created (negative price refused). `nb_ru_bad_lines` would need a seeded quote with an unreadable line.
- Rollup with no matching lines: all 10 returned blank (not 0) on the 4 quotes with no associated line item. The formulas already handle blank.
- The red outline: all 10 rollups returned correct values, including the 9 that showed the outline. So the outline did not stop any rollup from calculating. What it means is not learned. The API shows the same definition keys for all 10.
- Next: the optional rounding probe. Added case `rounding-probe-exact-half` (list 40000, net 35998, effective discount 10.005 percent). The engine rounds half up to 10.01, which gives Sales Manager. A result of 10.00 would give nobody. Case list is now 44. Seed first, then compare.

## Live build, step 5: seed the rounding probe (2026-12-01)

- Run 46685274210: SUCCESS. 1 quote and 2 lines created for `rounding-probe-exact-half`, 2 associations, all other cases found in state with 0 creates. Next: compare.

## Live build, step 5: compare with the rounding probe (2026-12-01)

- Run 46685462953: SUCCESS. `results/COMPARE.md`: PASS, 44 of 44 matched, 0 mismatched, 0 not calculated, 1,325 values matched. The rounding probe quote came back `approval_required` with approver `sales_manager`, the same as the engine. A discount of 10.00 would have given `auto_approved`, so HubSpot did not round the half down. The exact returned discount text was not in the report, so compare now writes it for the probe case (small change, own commit) and runs once more, read only.

## Live build, step 5: compare, run 2 (2026-12-01)

- Run 46685964311: SUCCESS. PASS, 44 of 44 matched, 1,325 values. `## Rounding probe` in `results/COMPARE.md`: `nb_annual_list 40000.00, nb_annual_net 35998.00, nb_effective_discount_pct 10.01`. HubSpot rounded the half up, as the engine does. The approver `sales_manager` follows from the 10.01. Recorded as a finding for this one case, not as a general rule for HubSpot.
- Next: a last read-only `discover` for the account counts, then `steps: []`.

## Final state, live build, 2026-12-01

- Run 46686639884 (read-only discover): quotes 54, line items 97, products 0, deals 0. `nb_` properties: 17 on line items, 39 on quotes (56 in all).
- Quotes 54 = 44 seeded + 4 half-made credit quotes + 6 probe quotes. Line items 97 = 85 on the 44 seeded quotes + 3 positive lines of the credit cases that were created but never associated (ex05, ex09, one-time-credit) + 8 probe lines + 1 `probe-negative-price` line. None of the leftover records can be completed or deleted by this build.
- Result: 44 of 44 seeded quotes matched the engine and the simulator. All 10 rollups matched their expected values. 4 credit cases are not tested live (HubSpot refuses a negative price). Two rollups have no discriminating data.
- Not built, by decision: the approval workflow is shown as a design only. Nothing in HubSpot reads `nb_route_outcome`.
- Tests: 273 passed. `render_formulas.py --check`: up to date. Exhaustive engine check: 0 mismatches.
- `run_request.yaml` is `steps: []`.

## Group rename, 2026-12-03: preparation

- Renamed the invented company everywhere in the repository. The HubSpot property group is now `nb_approval` (label "NB approval"). Property names are unchanged. No generated report number changed (checked by a text comparison of every tracked file against the pre-rename tree with only the name strings mapped).
- `step_create_properties.py` now also (a) updates the group, label and description of an existing property, (b) sends a group-only update for each of the 10 rollups, which it never creates, (c) leaves an unchanged formula out of an update that changes other fields, (d) prints the number of creates and updates. 6 offline tests with a fake property store cover these paths.
- The workflow now runs from the branch `hubspot-sandbox`.
- Run 47169168286 (`ping`): SUCCESS. `ping ok: token present, portal check passed`. No file changed.

## Group rename, 2026-12-03: create_properties (move into `nb_approval`)

- Run 47169381667 (`create_properties`): SUCCESS. Created the group `nb_approval` on quotes and on line items (201 each). Updated 56 properties with a group-only change (200 each): 46 properties made through the API and the 10 rollups made by hand in the UI. The API accepted the group-only update on the rollups, so they moved too. `creates: 0 updates: 56`, `failures: none`. 56 of 56 `nb_` properties exist. No formula was sent. Nothing was deleted: the earlier group still exists in the account (confirmed by the next discover run).

## Group rename, 2026-12-03: discover (first run)

- Run 47169577915 (`discover`, read only): SUCCESS. Quotes 248 properties, line items 157. `nb_` properties: 39 on quotes, 17 on line items (56). All 10 rollups found, each now in group `nb_approval` (`discovery/rollups.json`). The `differs_from_expected=['fieldType']` text is the same as in run 46681458420 (the definition file says `number`, HubSpot reports `calculation_rollup`). The old note about `nb_rule_*` as "unexpected" names is the same false alarm as before: those are quote rules, not rollups.
- The group lists show both groups on quotes and on line items. The earlier group is still in the account: HubSpot lets this build leave it in place, and nothing here deletes it.
- Found: this run saved the earlier group's name and the portal ID in `discovery/`. Changed `step_discover.py` so that the earlier group is saved as `earlier_group_name_withheld` (label "Earlier group (name withheld)"; every other group is saved as HubSpot returned it) and the portal ID is not saved. The step is read only, so it runs again with that change.

## Result files removed, 2026-12-03

- `results/probe_results_run1.json` to `probe_results_run4.json` (file removed later; the findings are summarised in this log) were written by the probe step in runs 46662368333, 46663411433, 46664138134 and 46664544142. They hold the requests and replies of the probe rounds, which name the earlier group in every property body. They cannot be regenerated without running the probe again (which creates and archives properties), so they were removed from the working tree. Their findings are kept in `NOTES.md` and in the entries above. The seed-case test that read them for probe record titles now checks that no seeded title starts with `NB-TEST probe`.
- Superseded by the runs of 2026-12-03 (rewritten by the workflow): `discovery/*.json`, `results/create_properties.json`, `results/ROLLUPS_TO_CREATE_IN_UI.md`, `state/properties.json`.

## Group rename, 2026-12-03: discover (second run, after the change above)

- Run 47170132761 (`discover`, read only): SUCCESS. `discovery/` no longer holds the earlier group's name or the portal ID. Same counts as the first discover run.

## Group rename, 2026-12-03: rollup_check

- Run 47170314359 (`rollup_check`, read only): SUCCESS. 440 of 440 rollup values matched (10 rollups on 44 quotes), 0 mismatched, 0 blank. The 4 quotes with no associated line items returned blank for all 10 rollups, as before. The rollups give the same values after the move to the new group.

## Group rename, 2026-12-03: compare

- Run 47170541508 (`compare`): SUCCESS. `results/COMPARE.md`: PASS, 44 of 44 quotes matched, 0 mismatched, 0 not calculated, 1,325 of 1,325 values matched. Same counts as the runs of 2026-12-01. Nothing went blank after the move.

## Group rename, 2026-12-03: create_properties again, then steps empty

- Run 47170726971 (`create_properties`): SUCCESS. `creates: 0 updates: 0 (properties updated 0, rollups moved 0, unchanged 56)`, `failures: none`. The step is idempotent after the move.
- Account after the runs of this date: the group `nb_approval` on quotes and on line items holds all 56 `nb_` properties (46 made through the API, 10 rollups made by hand in the UI, all moved by a group-only update). 44 seeded NB-TEST quotes still match the engine, 1,325 values. The earlier group still exists on both objects, because this build deletes nothing in HubSpot; removing it is a manual step in the HubSpot UI.
- `run_request.yaml` is `steps: []` again.

## Account check changed to a secret, 2026-12-03

- `client.py`: the expected account ID no longer sits in the code. It comes from the environment variable `HUBSPOT_PORTAL_ID` (in the workflow: the repository secret of the same name). If the variable is missing or empty, `connect()` aborts before any request. If the account ID differs, it aborts. Independently of the ID, it aborts unless the account reports `accountType` `DEVELOPER_TEST`. Both must hold. The type rule is a constant in the file; no variable or argument changes it. The log line no longer prints the account ID.
- 24 offline tests with a fake transport cover each abort path (missing or empty variable, missing token, wrong ID, wrong type with the right ID, failed account read), the success path, and that nothing is printed that holds the ID or token.
- The account ID and display name were removed from the code, the docs and the saved results.
- The repository secret `HUBSPOT_PORTAL_ID` has to be added before the next live run. Until then a live run stops with `HUBSPOT_PORTAL_ID is not set or is empty` and contacts nothing. No live run was made after this change.
