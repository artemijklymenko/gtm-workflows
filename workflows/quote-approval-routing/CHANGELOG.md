# Change log

One entry per change, in the order the changes were made. Each entry says what changed, why, and what the
test runs showed before and after. Every number comes from a real run of `python -m pytest -q`,
`python scripts/exhaustive_check.py` and `python hubspot/render_formulas.py --check`.

These changes follow an independent review of the project. Rule changes that need the owner's decision are
marked "for Artem to confirm" and are also listed in DESIGN.md section 7.

Baseline before any change in this log: 164 tests passed. The exhaustive check ran 62,292 generated quotes
with 0 mismatches. The formula file was up to date.

## A1. Reasons are tested

Why: the review changed the payment-terms reason to name the discount rule's approver. All 164 tests and the
exhaustive check still passed, because nothing looked at the reason text.

What changed:
- New `tests/test_reasons.py` (16 tests). Exact-text tests for each kind of reason: discount (Sales Manager,
  VP Sales, Finance), term with a note, term without a note, payment terms, and "No approval needed". Plus tests
  where the three rules ask for three different approvers, and where two rules ask for the same approver.
  The approver labels in these tests are typed in, not read from the YAML.
- New grid-wide structural check, `reason_problems` in `tests/quote_grid.py`, called for every quote by
  `find_mismatches` (so by pytest and by the exhaustive check). Each rule that asks for an approver must have
  exactly one reason, in the order discount, term, payment terms. That reason must name the label of the approver
  that rule asked for, and no other approver's label. When no rule asks, there is one "No approval needed" reason.

Choice: structural check, not oracle-written reasons. An oracle that writes its own reason text would need the
same wording logic as the engine, so it would become a copy of the engine and agree with it even when both are
wrong. The structural check states only what must be true (right rule, right label) and shares no wording code.

Tests: 164 passed before, 180 passed after. Exhaustive check: 62,292 quotes, 0 mismatches before and after.
Formula check: up to date.

Proof that the new checks can fail. The review's breakage (payment-terms reason names the discount rule's
approver) was applied to a scratch copy under /tmp:
- Old test suite and old exhaustive check on the broken engine: 164 passed, 0 mismatches. The bug was invisible.
- New test suite on the broken engine: 6 failed, 174 passed. The exhaustive check reported 11,794 mismatches
  in 62,292 quotes.
- The real engine was not changed by this proof.

## A2. Sanity limits on huge values

Why: a quantity of 1e30 (or a unit price of 1e30) made the engine fail with `engine_error`, because the exact
decimal maths cannot round a number that large. The independent oracle said `auto_approved` for the same quote.
A quote like that must go to deal desk. The engine did, by accident, with a misleading code. The oracle approved it.

What changed:
- `policy/approval_policy.yaml`: new `sanity_limits`: `max_quantity: 1000000`, `max_unit_price: 10000000`.
  They are first-draft numbers, far above any real Nethbrook line, and also keep the maths in the exact range.
- Engine (`routing/input_checks.py`): a recurring line with a quantity above the limit, or a unit price (by
  size, so a credit too) or list unit price above the limit, is `malformed_input`, so deal desk. A whole number
  too large to convert to a float (for example 10 to the power of 400) no longer crashes `is_number`.
- Oracle (`tests/oracle.py`): the same two limits typed in as literals, and the same large-integer fix.
- Grid (`tests/quote_grid.py`): six new junk values on every field: 1,000,000, 1,000,001, 10,000,000,
  10,000,001, 1e30 and -1e30.
- HubSpot generator (`hubspot/render_formulas.py`): the "line unreadable" formula now has the three limit tests,
  read from the YAML. The generated JSON was regenerated. The simulator (`hubspot/formula_eval.py`) rounds with
  a wider precision, so a huge value rounds instead of raising.
- Tests: 7 new malformed-input cases, one test that values exactly on the limits are still accepted, one test
  that the formulas read the limits from the YAML.
- `docs/policy.md`: new row in the deal-desk table. `DESIGN.md` section 7: the limits are listed for Artem.

Before (new tests and grid, old engine): 9 tests failed, 179 passed; the exhaustive check showed 36 mismatches.
After: 189 passed. Exhaustive check: 62,532 quotes (240 more, from the new junk values), 0 mismatches.
Formula check: up to date. A one-off run of every representable quote in the full grid through the generated
formulas in the simulator: 60,786 quotes, 0 differences from the engine.

## A3. A negative one-time line goes to deal desk (rule change, for Artem to confirm)

Why: the policy ignored one-time lines completely, so a negative one-time line (a "one-time credit") hid a
discount. Example `09_deal_desk_one_time_credit.json`: 40,000 a year at list price plus a one-time credit of
-8,000. That is a 20% discount in effect. The old engine said `auto_approved`, "discount 0.0%".

What changed:
- New rule: a one-time line with a negative unit price sends the quote to deal desk with check code
  `one_time_credit` and the reason "One-time line '<name>' is a credit. A one-time credit can hide a discount,
  so a person must look at it". Positive and free one-time lines stay ignored. A quote that also needs fixing
  by the rep still goes back to the rep first, like every other deal-desk check.
- Engine (`routing/engine.py`), oracle (`tests/oracle.py`, typed in), grid (new `one_time_credit` flag in the
  pre-check grid, now 9 policy flags), example 09, tests (5 new, example table updated).
- HubSpot: new line field `nb_line_one_time_credit`, new quote rollup `nb_ru_one_time_credit_lines`, new
  `nb_dd_one_time_credit`, added to the deal-desk total and to the blank-input safety net. Generated JSON
  regenerated (properties went from 53 to 56).
- Docs: YAML comment on line types, `docs/policy.md` (maths section, deal-desk table, choices made),
  `DESIGN.md` section 7 (decision for Artem: deal desk, or count the credit as a discount for the bands).

Before (new tests and grid, old engine): 5 tests failed, 190 passed; the exhaustive check showed 1,988
mismatches. After: 195 passed. Exhaustive check: 65,772 quotes (3,240 more, from the new flag), 0 mismatches.
Formula check: up to date. One-off run of every representable quote in the full grid through the generated
formulas in the simulator: 63,954 quotes, 0 differences from the engine.

## A4. Engine readability (behaviour unchanged except the percentage display)

Why: the review found places in `routing/engine.py` that were harder to read than they need to be.

What changed (all in `routing/engine.py`, plus the tests that assert reason text):
- `discount_rule` no longer loops with a `break` and reuses the last `band` variable. A new helper, `band_for`,
  returns the band and raises a clear `ValueError` if none fits, so a broken YAML (a last band that has an upper
  limit) cannot silently use the last band. `route_quote` turns that error into deal desk (`engine_error`),
  like any other unexpected error. New test for this.
- Reasons format the percentage from the exact decimal, not from a float, with two decimals: "22.00%", "10.01%",
  "0.00%". Before, the text was "22.0%" or "10.01%", depending on the value. `build_reasons` now receives the
  decimals directly. Tests that assert text were updated; one new test covers the display at the 10% edge.
- The mixed-terms check is now `lines and any(...)`, with a comment that says why an empty list is safe.
- Comment on `list_unit_price in (None, 0)`: it matches a missing price and 0 or 0.0.
- In `evaluate_quote` (the function the review called `route_quote`) the second use of `problems` is now
  `unroutable`.
- Renamed `exact` to `to_decimal` and `stopped` to `result_before_rules`, at every call site.

Engine size: 262 lines before, 277 after (the new helper, its error message and the extra comments).

Before: 195 tests passed. After: 197 passed (one new test for the band helper, one for the percentage display). Exhaustive check: 65,772 quotes, 0 mismatches
before and after (the oracle does not compare reason text, so this confirms the numbers, outcomes and approvers
did not move). Formula check: up to date.

## A5. Docs honesty and completeness

Why: the review found claims that said more than the project does, and tables that left out cases the engine
already handles.

What changed (docs, comments and two test cases; no behaviour change):
- Reworded the overstated claim "every policy number lives in the YAML, change this file, not the code" in
  the engine docstring, the YAML header, the formula generator docstring, `docs/policy.md` and DESIGN.md. The
  new wording: the numbers and thresholds live in the YAML; the structure of the rules is in code, so adding a
  band or a new check is a code change.
- `docs/policy.md`, deal-desk table: added a quantity of 0 or below, a line discount outside 0 to 100, and
  whole-number floats such as 30.0 days or 12.0 months (deal desk today; not changed). Added a note that payment
  terms of 0 days are accepted with no approval. The two float cases are pinned by new tests.
- `docs/policy.md`: new "Known gaps" section with nine gaps, each marked accepted, mitigated or open (5 open,
  3 accepted, 1 accepted for now; none is marked mitigated, because nothing in the build reduces them yet
  beyond what the entry says).
- `DESIGN.md` section 7: added month-to-month versus pilot approver, annual versus total contract value for
  bands, deal splitting and list price source. Together with the A2 and A3 entries and the existing Finance
  question, section 7 now lists every open decision.

Before: 197 tests passed. After: 199 passed. Exhaustive check: 65,772 quotes, 0 mismatches. Formula check: up to
date.

## B. README and root index

Documentation only. `workflows/quote-approval-routing/README.md` replaces the placeholder (status, workflow diagram,
policy summary, design decisions, what breaks, what was cut, known gaps, how it is tested, how to run it). The
root `README.md` now describes the repo and lists the one build on this branch with its real status. Every
number in the README comes from the runs recorded above: 199 tests, 65,772 generated quotes, 0 mismatches,
56 generated HubSpot properties, and the breakage proof re-run on the final code (6 tests fail, 11,794
mismatches). The proof against the pre-review suite: 164 tests pass.

## C. Docs consistency pass

Documentation only, plus one cosmetic print fix. Engine behaviour is unchanged.

- `README.md`, `DESIGN.md`: mermaid labels with parentheses, colons or commas are now in double quotes (README nodes B and C, edge labels with commas; DESIGN node H and one edge label). The diagrams are otherwise unchanged.
- `hubspot/BUILD_LOG.md`: dated note at the end with the current counts (56 properties, 9 examples, 13 formula tests, 63,954 representable quotes). The old entry is kept as written.
- `DESIGN.md`: sections 2, 3 and 4 now say what is built (offline) and what is planned (workflow, compare script, test quotes in the CRM). The design itself is unchanged. The blank-input question is first in section 6.
- `hubspot/NOTES.md`: the blank-input assumption is now item 1 and marked as the first thing to verify, with what would change if blanks blank the result.
- `CHANGELOG.md`: engine size corrected to 277 lines (was 275).
- `scripts/route_example.py`: prints "1 month" for a one-month term (was "1 months").

## D. Integration pass (2026-12-01)

Documentation only. Engine behaviour is unchanged.

- Wording annotation: entries above that say "for Artem" (header, A3 and the section 7 references) use the
  wording of the time. The owner's decisions are now listed under "Open decisions (owner to confirm)" in
  DESIGN.md section 7.
- `hubspot/BUILD_LOG.md`: two first-person sentences made neutral.
- The `hubspot-sandbox` workflow is manual only on the combined branch (see the root `.github/workflows`).

## D1. Formula grammar: no `endif` after an `else` (found by the live probe, 2026-12-01)

Why: the first probe run against the developer test account (run 46662368333, probe round 1)
refused every `if` formula that had an `else` and ended in `endif`. The error was
`Unable to parse calculation formula in line 1 and column 45 (ParserException)`, with the column on the `endif`.
HubSpot's own formulas end an `if ... else ...` without `endif`. Round 2 (run 46663411433) showed the forms
without `endif` parse, including `elseif` chains and nested `if` with and without parentheses.

What changed:
- `render_formulas.py`: `if_chain` no longer writes `endif`. A value that is itself an `if` is put in
  parentheses (`group`). The four inline formulas that used `endif` (`nb_line_annual_net`, `nb_rule_payment_terms`,
  `nb_required_approver`, `nb_route_outcome`) were rewritten the same way. No policy number changed.
- `formula_eval.py`: the simulator now takes `endif` only on an `if` that has no `else`, and raises an error on
  `else ... endif` or on an `if` with neither, as the API does.
- `tests/test_hubspot_formulas.py`: two new tests. No generated formula contains `endif` or a bare nested `if`.
  The simulator rejects `else ... endif`.
- `generated/property_definitions.json` regenerated.

Tests: 199 passed before, 201 after. `render_formulas.py --check`: up to date. Exhaustive engine check: 0 mismatches.
One-off run of the generated formulas in the simulator over the full grid: 63,954 representable quotes of 65,772,
0 mismatches against the engine (before this change the same figure was 0 as well).
Not covered: that HubSpot accepts the full generated formulas. The create step is the first test of that.

## D2. Formula grammar: blank inputs, `is_present` on text and checkboxes (found by the live probe, 2026-12-01)

Why: probe rounds 2 to 4 (runs 46663411433, 46664138134 and 46664544142) read how HubSpot treats a blank input.
Assumption 1 in `hubspot/NOTES.md` (a blank in a condition counts as false) was wrong. What HubSpot did:
- `if x > 5 then 'big' else 'else_branch'` with x blank gave blank, not the else branch.
- `and` and `or` read left to right. `is_present(x) and x > 5` gave false. `x > 5 and is_present(x)` gave blank.
  `not is_present(x) or x <= 0` gave true. `x <= 0 or not is_present(x)` gave blank. `true and blank` and `false or blank` gave blank.
- `not (x > 5)`, `bool(blank)` and `string(blank) = 'recurring'` gave blank.
- `is_present(x)` on a select, text or checkbox property gave false even when a value was set. It worked as
  `is_present(string(x))` and `is_present(bool(x))`.
- `(if is_present(x) then x else 0) + 1` gave 1 on a blank and 8 on 7.
The simulator had treated a blank condition as false. Under HubSpot's rules the old formulas gave a wrong answer
for 31 of the 63,954 representable grid quotes. Examples: a line with a blank kind or a blank billing frequency gave
`approval_required / sales_manager` where the engine says `deal_desk`, and a blank currency or a quote with no
lines gave a blank answer. In the 164 one-field-blank variants of the example quotes (new test), 29 failed.

What changed:
- `formula_eval.py`: the simulator now follows the blank rules above (`and`, `or`, `not`, `if`, `bool`, `string`).
- `render_formulas.py`: every comparison on a value that can be blank is written behind its own `is_present`
  check (`text_is`, `positive`), or the value is wrapped as `(if is_present(x) then x else 0)` (`blank_to`).
  Line formulas: `nb_line_is_recurring`, `nb_line_one_time_credit`, `nb_line_bad`, `nb_line_billings_per_year`,
  `nb_line_no_autorenew`. Quote formulas: `nb_annual_list`, `nb_annual_net` (a blank rollup counts as 0 there, and
  `nb_dd_unreadable` still reads the raw rollups), `nb_rule_term`, `nb_fix_missing_term`, `nb_dd_currency`,
  `nb_dd_no_recurring`, `nb_dd_mixed_terms`, `nb_dd_no_list_price`, `nb_dd_one_time_credit`. No policy number changed.
  The property count is still 56.
- `tests/test_hubspot_formulas.py`: three new tests. One blank field at a time on every example quote (164 variants,
  including a quote with no lines): the answer is never blank and equals the engine. `is_present` is only used on
  numbers or on `string()` and `bool()`. Nine blank-rule cases read from HubSpot are pinned in the simulator.
  Two assertions on the exact `nb_annual_list` and `nb_annual_net` text were updated.

Tests: 201 passed before, 204 after. `render_formulas.py --check`: up to date. One-off run of the formulas in the
simulator over the full grid (63,954 representable quotes): 31 mismatches with the old formulas under the new
blank rules, 0 after.
Not verified: how a HubSpot rollup treats a quote with no lines (blank or 0), and `not`, `elseif` conditions
and `max` with a blank (the sim assumes blank for each). The guards do not depend on the answer.

## D3. Formula grammar: read a text calculation through `string()` (found by the first create run, 2026-12-01)

Why: the first `create_properties` run (run 46667609333, `hubspot/results/create_properties.json`) was refused for
`nb_rank_payment_terms` with `Sub-expression output type: String is not compatible with input type: BigDecimal`.
The formula compared the calculated text property `nb_rule_payment_terms` by its bare name. A bare name reads as a number
(the docs say so, and no probe covered a calculated text property). The same mistake sat in `nb_rank_discount`,
`nb_rank_term` and `nb_dd_term_not_covered`. Those were not tried yet, because they wait for the rollups.

What changed:
- `render_formulas.py`: `rank_formula` and `nb_dd_term_not_covered` write `string(nb_rule_...) = '...'`.
- `tests/test_hubspot_formulas.py`: new test. Every use of a text or select property in a formula, including
  calculated ones, sits directly inside `string(`.
- `generated/property_definitions.json` regenerated. No policy number changed.

Tests: 204 passed before, 205 after. `render_formulas.py --check`: up to date.
Live result: see BUILD_LOG.md, step 4, second run.

## D4. Safety net: a blank missing-term rollup counts as unreadable (found by a read-only review, 2026-12-01)

Why: `nb_dd_unreadable` says that any blank rollup sends the quote to deal desk. The formula listed nine of the ten
rollups. `nb_ru_missing_term_lines` was not listed. The review blanked one rollup at a time in the simulator on the
nine example quotes. A blank `nb_ru_missing_term_lines` left a Sales Manager quote at `approval_required`, because
`nb_fix_missing_term` reads a blank as 0 and nothing else looked at it. HubSpot has not been asked what a rollup gives
when it has nothing to add up (open question in NOTES.md), so this is a gap in the guard, not an observed failure.
`nb_ru_recurring_lines` was also not listed, but a blank there already sends the quote to deal desk through
`nb_dd_no_recurring`, so it was left alone.

What changed:
- `render_formulas.py`: the `readable` condition of `nb_dd_unreadable` also requires `is_present(nb_ru_missing_term_lines)`.
  The formula is 618 characters (was 539). `nb_dd_unreadable` is one of the 21 quote calculations that do not exist
  in HubSpot yet, so no live property needs an update.
- `generated/property_definitions.json` regenerated.
- `tests/test_hubspot_formulas.py`: new test `test_a_blank_rollup_never_approves`. Each rollup is blanked on its own, and
  then all ten together, on each of the nine example quotes. The result must be `fix_and_resubmit` or `deal_desk`.
  The test fails without the change (1 failed) and passes with it.

Tests: 205 passed before, 206 after. `render_formulas.py --check`: up to date. Exhaustive engine check: 0 mismatches.

## E1. Seed and compare steps, written and tested offline, not run (2026-12-01)

Why: the live build stops at the 10 rollups, which need the UI. So that the only thing left is to list the steps in
`run_request.yaml`, the seed and compare steps are written now. DESIGN.md section 8 has the amendment, written first.

What changed:
- New `hubspot/step_seed.py`, `hubspot/step_compare.py`, `hubspot/seed_cases.py`, `hubspot/seed_cases.yaml` (47 cases).
- `hubspot/run.py`: the project folder is also on the import path, so the compare step can import the routing engine.
- `tests/test_hubspot_formulas.py`: `representable` now comes from `hubspot/seed_cases.py` (one copy, same code).
- New tests: `tests/test_seed_cases.py` (10), `tests/test_seed_step.py` (11), `tests/test_compare_step.py` (42, 23 of them cases of the match rule), with `tests/fake_hubspot.py`.
- Docs: README status, DESIGN status lines and section 8, `hubspot/NOTES.md` (three items not verified), `hubspot/BUILD_LOG.md`
  (includes the review of the 21 waiting formulas).
- `run_request.yaml` is unchanged: `steps: []`.

Tests: 206 passed before (after D4), 269 after. `render_formulas.py --check`: up to date. Exhaustive engine check: 0 mismatches.
Not covered: any live behaviour. The fake client follows the HubSpot calls that the probes proved, plus the association call and the
association read, which no probe tried.

## E2. Seed: four credit cases cannot be seeded (found by the first live seed run, 2026-12-01)

Why: HubSpot refuses a negative line item `price`. Creating a line with `price` -15000 returned HTTP 400, `Price: '-15000' was not valid (must not be negative)`, subCategory `INVALID_PRICE`. The same error came for -8000, -1000 and -11875. A probe (`probe_price`, run 46683100767) created a line with price 0 and tried to update it to -5 and -0.5. Both updates returned the same 400. So a negative price cannot be written at all through the API.

What changed:
- `hubspot/seed_cases.py`: new `negative_price(quote)`. `build_cases` skips a case with a negative unit price and lists it in `skipped` with the reason. `representable` is unchanged, so the formula simulator tests still cover credits.
- Skipped cases (4): `ex05-finance-hidden-discount-and-credit`, `ex09-deal-desk-one-time-credit`, `dd-credit-only-zero-list`, `one-time-credit`. The case list is 43, not 47.
- `hubspot/step_probe_price.py`: new step, one probe line named `NB-TEST probe-negative-price`, never associated.
- Tests: the in-memory fake refuses a negative price on create, as HubSpot did. Seed and compare tests count 43. The two credit pre-checks are still checked against the engine, from the recipe, without seeding.
- Not changed: the policy, the engine, the formulas, the tolerance, the expected values. The engine still handles credits. HubSpot cannot hold them as a negative price, so the credit rules (`nb_line_is_credit`, `nb_ru_one_time_credit_lines`, `zero_annual_list` from a credit) cannot be tested live with this data model.

Test run after: 269 passed. Exhaustive check: 0 mismatches. `render_formulas.py --check`: up to date.

## E3. Rounding probe case (added after 43 of 43 matched, 2026-12-01)

Why: DESIGN section 6 and NOTES.md left open how HubSpot rounds an exact half. Added one seed case, `rounding-probe-exact-half`: list 40,000, net 35,998, effective discount 10.005 percent. The engine rounds half up to 10.01, which is over the 10 percent first tier of band B (Sales Manager). 10.00 would need nobody, so a different rounding changes the approver. `hubspot/seed_cases.py` (new recipe `rounding_probe`), `seed_cases.yaml`, one new test. Seed and compare tests count 44. No change to the policy, engine, formulas, tolerance or expected values. A mismatch on this case is a finding, not a fault to fix.

Also in this commit: `hubspot/step_rollup_check.py` (read only) with `tests/test_rollup_check_step.py`.

Test run after: 272 passed. Exhaustive check: 0 mismatches. `render_formulas.py --check`: up to date.

## README accuracy pass (6 December 2026)
- Reworded: the opener now says that reps, approvers and the deal desk would all work from the same answer once the approval workflow is built, because no workflow exists yet.
- Moved: "What it found" now follows the diagram and "Status" follows it. A glossary link is the last Limits bullet.
- Doc test added: `tests/test_readme_pattern.py` pins the heading order, Limits above the diagram and inside the first 30 lines, the glossary link, and the conditional wording in the opener. The earlier entry said no doc test pinned this README.
- Tests: 303 before, 305 after (two new doc tests). The test counts in the README are updated. `hubspot/STATUS.md` still says 303.

## Final accuracy pass (6 December 2026)
- Reworded: "The approval workflow reads only the one field" is now "would read", because the workflow is not built.
- Corrected: the list of test groups in "How it is tested" summed to 303. It now adds up to the 305 collected: scenario 83, boundary 77, reason 17, generated grid 9, HubSpot formulas 20, HubSpot build steps 97, doc tests 2.
- No test changed. Tests: counts unchanged at 305.

## Company rename
Renamed the invented company; the earlier name turned out to belong to a real business.

## HubSpot group move and account check
- `step_create_properties.py` updates an existing property's group, label and description with a body that holds only the changed fields, sends a group-only update for each existing rollup (it still never creates one), leaves an unchanged formula out of an update, and prints the number of creates and updates. 6 offline tests. Live: 56 group updates, then 0 creates and 0 updates (BUILD_LOG.md, 2026-12-03).
- `client.py` reads the expected account ID from `HUBSPOT_PORTAL_ID` and, independently of the ID, requires the account type `DEVELOPER_TEST`. A missing or empty variable stops the run before any request. 24 offline tests. The account ID is no longer in any file, and `discover` no longer saves it.
- Tests: 273 before, 303 after (6 + 24 new). The exhaustive check and `render_formulas.py --check` are unchanged.

## README first screen for a non-engineer (6 December 2026)
- Moved: the README now opens with the problem (reps do not know who must approve a quote, so quotes wait), then a short Limits block, the workflow diagram, a three-bullet Status and a five-bullet "What it found". The eight HubSpot status bullets moved to the new `hubspot/STATUS.md`, with only the file paths adjusted. `hubspot/BUILD_LOG.md` was not touched.
- Reworded: the sentence "Each item below is real." was cut. "All 164 tests" now reads "All 164 tests that existed at the time", because the count is historical. Rollup and oracle are explained where they first appear. The closing line about the AI coding assistant was removed, since it is stated once in the top-level README.
- No doc test pins the README of this build, so none changed. Tests: counts unchanged.

## Scope of the HubSpot part and two policy gaps (14 December 2026)
- Reworded: the approval workflow in HubSpot is shown as a design and is not built, by decision. The calculated fields are the part that ran (44 of 44 quotes matched). README, `hubspot/STATUS.md`, DESIGN and the build log say so.
- Added to the known gaps in `docs/policy.md`, `DESIGN.md` section 7 and the README: one approval ladder where the highest approver replaces the others, and Sales Manager discount limits of 20%, 25% and 15% in bands A, B and C (read from `policy/approval_policy.yaml`). No policy number or engine behaviour changed. The README doc test now pins the new wording. Tests: counts unchanged.
- 2026-12-14 README: added an "In short" section (rule, boundary, decision, result on the synthetic data), pinned by a doc test. No number or code changed.
