# HubSpot design: Nethbrook quote approvals

Status: design written before the build, amended on 2026-12-01 after live probes and the first live seed and compare runs (section 8). Built and run in the developer test account: all 56 properties, 44 seeded quotes with 85 lines, compare 44 of 44 matched. The 4 credit cases could not be seeded because HubSpot refuses a negative line item price. The approval workflow is shown as a design and is not built, by decision. Facts marked "open" are not verified.

## 1. The problem

- Nethbrook reps send quotes with discounts, odd terms and long payment terms. Someone must approve the risky ones.
- The rules live in `policy/approval_policy.yaml`. A tested Python engine already applies them.
- The job: make HubSpot apply the same rules inside its own quote approvals, with no second system at approval time.

## 2. The workflow

```mermaid
flowchart TD
  A[Rep builds quote in the quote tool] --> B[Line fields calculate]
  B --> C[Rollups and quote fields calculate]
  C --> D[Fields end in Required approver and Route outcome]
  D --> E[Rep sets Internal quote status to Pending approval]
  E --> F{Workflow reads Required approver}
  F -->|none| G[Auto-approve]
  F -->|"Sales Manager, VP Sales or Finance"| H["Add approval step, then start approval flow"]
  F -->|fix and resubmit| I[Back to rep with the message]
  F -->|deal desk| J[Deal desk review]
  F -->|blank or anything else| J
  H --> K[Approver decides]
  J --> K
  K --> L[Rep is notified]
  G --> L
  I --> L
```

Shown as a design, not built, by decision: this whole workflow. No workflow exists in HubSpot, and the build stops at the calculated fields. The design is that it is the one HubSpot generates for quote approvals and only branches on `nb_required_approver`.

## 3. Decisions and why

Each item says what exists in the repo today and what is planned.

- **Native HubSpot fields.** Calculated properties on line items, rollups onto the quote, calculated quote properties. A CRM admin can read and fix fields. Code hidden in a workflow is harder to maintain. Built: the property definitions (56) in `hubspot/generated/property_definitions.json`. Created in HubSpot: 25 (inputs, line item calculations, 6 quote calculations). Blocked: the 10 rollups (the API refuses them; UI needed) and the 21 quote calculations that read them.
- **One field drives the workflow.** `nb_required_approver` holds one of: none, sales_manager, vp_sales, finance, fix_and_resubmit, deal_desk. `nb_route_outcome` holds the engine's outcome name. A policy change changes field formulas, never the workflow. Built: both fields are defined and tested in the offline simulator. Planned: the workflow that reads them.
- **Formulas are generated from the YAML.** A script writes every formula. Thresholds are not typed by hand. Changing a number means editing the YAML and re-running the script. Changing the structure (a new band or check) also means changing code. A test fails if the generated formulas are out of date. Built and tested.
- **The Python engine is the reference.** Built: the simulator runs the generated formulas and a test compares them with the engine on the examples, a slice of the grid and every rule edge. Written, not run: seeding 47 test quotes in HubSpot from the same raw values and comparing the answers field by field (`step_seed.py`, `step_compare.py`, offline tests with a fake client). No test quote exists in HubSpot yet.
- **Fail closed.** Any unknown, blank or unreadable input routes to deal desk. A blank `nb_required_approver` never auto-approves. Built: the formulas and tests for blank inputs, in the simulator only. The live account showed that a blank in a comparison blanks the whole `if` (it does not count as false), so each comparison is written behind an `is_present` check (section 6, CHANGELOG D2). The formulas that read rollups have not run in HubSpot. Planned: the workflow's default branch is deal desk, and a blank `nb_required_approver` is treated as deal desk.
- **Highest approver wins.** Each rule names an approver. The quote goes to the highest one. Per-rule result fields show a human why. Built in the engine and the formulas.
- **Quote totals are not trusted.** HubSpot totals can include fees and taxes. The maths uses stored list price, unit price, quantity, discount and billing frequency from each line. Built in the engine and the formulas.

## 4. What breaks first, and the guard

Status: Built means it exists in the repo and is tested offline. Planned means it is not built yet.

| Risk | Guard or check | Status |
| --- | --- | --- |
| Calculated fields lag when the rep submits | A compare script polls and reports fill time. The workflow waits, then re-checks that `nb_route_outcome` is not blank. | Compare step written, not run; no workflow exists. Probe: a calculation on a new record filled within seconds; a record that existed before the property was not recalculated in 60 seconds. |
| Rep edits a line's unit price | List price is stored apart on the line (`nb_list_unit_price`). Lower price counts as discount. | Built (engine and formulas). |
| Quote-level discount or fees hide in totals | Totals are never used. A quote-level discount sends the quote back to the rep. | Built (engine and formulas). |
| Rounding differs at exact thresholds | Test quotes sit on each edge in the offline tests. In HubSpot, the compare would check the rounded list, net and discount. Exact-half case is open. | Edge tests built. HubSpot compare written, not run. |
| Policy drifts between YAML and HubSpot | Generated formulas plus a test that fails when stale. | Built for the generated file. Drift inside HubSpot is not checked yet. |
| Lines with mixed terms | Mixed terms route to deal desk. | Built. Covered by the engine tests. A test quote in HubSpot is planned. |
| Payment terms missing | Routes to fix and resubmit. | Built. Covered by the engine tests. A test quote in HubSpot is planned. |
| Quote made outside the quote tool, totals blank | Blank inputs route to deal desk. The workflow also checks that the outcome field is not blank. | Formulas built and tested in the simulator for one blank field at a time. Not run in HubSpot yet. Workflow check planned. |
| Field is renamed or deleted in the portal | The compare run reads each field and fails on a missing one. | Written, not run (a missing property is a failure in compare). |

## 5. What was cut and why

- **Python engine in a workflow custom-code action.** It would give one implementation instead of two. Cut because: it needs an extra paid hub tier in a real account; policy hidden in code is harder for a CRM admin to maintain than fields; it needs another secret inside HubSpot; and it adds a runtime that can fail at approval time.
- **Chat notifications.** HubSpot's own approval notifications are enough for the demo.
- **Multi-user approver mapping.** The sandbox has one user. Every approver role maps to that user with a different message. No users are created or invited.

## 6. Open questions (not yet verified)

Answered by the live probe on 2026-12-01 (details in hubspot/NOTES.md):

- Does a blank input count as false in a condition? No. A blank comparison blanks the whole `if`. The formulas were changed (CHANGELOG D2). Answered.
- Can rollup properties be created through the API? No. The `fieldType` enum refuses `calculation_rollup`. Answered. The 10 rollups need the UI.
- Does the API formula grammar accept `round_nearest` and `round_down`? Yes, with values read back. Answered.
- Do quotes and line items accept calculation properties? Yes. Answered.

Still open:

- Can a custom calculated quote property be used in a branch of HubSpot's generated approval workflow? Not tried.
- How does HubSpot round an exact half (for example 10.005)? Answered on 2026-12-01: `nb_effective_discount_pct` came back 10.01 for 10.005, the same as the engine (case `rounding-probe-exact-half`). One case only.
- How long do rollup fields take to fill after a line change? Upper bound only: every rollup was filled on the first read of compare, about one minute after the lines were associated. Not measured closer.
- What does a sum, min or max rollup give for a quote with no lines? Answered on 2026-12-01: blank, for all 10 (4 quotes without lines).

## 7. Open decisions (owner to confirm)

- The policy numbers in the YAML are a first draft. Please review them.
- The approver roles: Sales Manager, VP Sales, Finance, Deal Desk.
- Should Finance be a second sequential step instead of "highest wins"? Today a quote that needs VP Sales and Finance goes to Finance only.
- Discount limits by band: the Sales Manager approves up to 20% in band A, 25% in band B and 15% in band C. Is the rise from A to B, and the fall in C, intended? It was a first-draft choice.
- Month-to-month versus pilot: month-to-month (Sales Manager) needs a lower approver than a 2 to 11 month fixed term (VP Sales). Is that intended? It was a first-draft choice.
- Bands on annual list value or on total contract value? Today a 36-month deal is sized like a 12-month one.
- Deal splitting: quotes are judged one at a time, so a deal split into two quotes can stay below a band or tier edge. Is that acceptable, or should related quotes be added up?
- List price source: the policy trusts the list price on the line. Should it be filled from the product catalogue and locked?
- One-time credits: a one-time line with a negative price now sends the quote to deal desk (`one_time_credit`). Before, one-time lines were ignored completely, so a one-time credit hid a discount and the quote could auto-approve. Is deal desk the right place, or should the credit count as a discount for the bands? Positive one-time lines stay ignored.
- Sanity limits on line values: a quantity above 1,000,000, or a unit price or list unit price above 10,000,000 (by size, for credits too), goes to deal desk as malformed input. The numbers are first-draft guesses and sit in the YAML. Please confirm or change them.

## 8. Amendments

### 2026-12-01: create the properties (step 4), before it runs

What will be created in the developer test account, and why:
- The property group `nb_approval` is created on quotes and line items if it is missing. The step keeps it, and moves any existing `nb_` property into it with an update that sends only the changed fields.
- Custom inputs: 4 on line items (`nb_line_kind`, `nb_list_unit_price`, `nb_term_months`, `nb_auto_renew`) and 2 on quotes (`nb_payment_terms_days`, `nb_quote_discount_pct`). Select and checkbox options are sent as label and value objects, as the probe showed the API wants them.
- Calculated properties from `generated/property_definitions.json`, in dependency order. A property is created only when every `nb_` property its formula reads already exists.
- Rollups cannot be created through the API: the `fieldType` enum refuses `calculation_rollup` (probe round 1). The 10 rollups are listed in `results/ROLLUPS_TO_CREATE_IN_UI.md` for someone to create in the HubSpot UI. The quote calculations that read them are not created until the rollups exist. Running the step again after that creates them. No other route is tried.
- The step is safe to run twice. An existing property with the same definition is left alone. One that differs is updated through the API. A property whose type differs is reported and not touched.
- A state file `state/properties.json` lists what exists after the run.

Why this order: one step at a time, so that a failure points at one change. Quote calculations come last because they depend on everything else.

### 2026-12-01: seed and compare (steps 5 and 6), written before the code, not run

Status: written before the code on 2026-12-01. Both steps have since run (BUILD_LOG.md). Differences from this text: 4 of the 47 cases were dropped because HubSpot refuses a negative line item price, and one rounding probe case was added, so 44 cases are seeded. `step_probe_price.py` and `step_rollup_check.py` were added. The text below is the plan as written.

**Order and gate.** The order is: create the 10 rollups in the UI, run `create_properties`, run `seed`, run `compare`. `seed` reads the property
lists of quotes and line items first. If any of the 56 properties is missing, it stops and creates nothing. Reason: HubSpot did not
calculate a record that existed before the property (NOTES.md, run 46663411433), and no step may delete a record. A quote seeded before
the 21 quote calculations exist would stay blank for good. A switch in `step_seed.py` (`ALLOW_SEED_WITHOUT_QUOTE_CALCULATIONS`, off) would lift
the gate. It stays off.

**What is seeded, and why.** Each case is one quote with its lines, taken from `hubspot/seed_cases.yaml` (one readable list, with a reason per case).
Numbers in the policy-edge cases are read from the policy file when the cases are built, not typed in. A case is seeded only if HubSpot can hold
its values (the `representable` rule the formula tests use, now kept in `hubspot/seed_cases.py`).

| Category | What | Why |
| --- | --- | --- |
| example | The 9 files in `examples/quotes` | The reference quotes the owner knows. Each outcome and approver is covered. |
| discount_band_edge | Annual list at the band limit and one cent over it (20,000 and 75,000), same discount | The band changes at the limit, so the approver changes. A rounding or comparison slip shows here. |
| discount_tier_edge | In each band, the first tier limit and the last tier limit, each at the limit and 0.01 points over | The approver changes at each limit. Tests `<=` against `<` and the rounded discount. |
| term_edge | Each edge of the term table: the first and last month of every row, and one month without auto-renew | The term rule picks a row by range. Covers the row that does not exist (1 month without auto-renew). |
| payment_edge | Net 30, 31, 60 and 61 | The two payment limits and the first day over each. |
| precheck_fix | No payment terms, a recurring line without a term | Two of the three reasons that send a quote back to the rep. The third, a quote-level discount, sits in example 07 together with a line without a term. |
| precheck_deal_desk | No recurring lines, a recurring line without a list price, only a recurring credit (annual list of zero) | The deal desk reasons that a rep cannot fix alone. A currency other than the policy currency and mixed terms sit together in example 08. |
| one_time_credit | A one-time line with a negative price | The credit that could hide a discount (DESIGN section 7). |

The list holds 47 cases: 9 example, 4 discount_band_edge, 12 discount_tier_edge, 12 term_edge, 4 payment_edge, 2 precheck_fix, 3 precheck_deal_desk, 1 one_time_credit. The seed step writes the count per category to `results/seed.json`.
No case sits on an exact half of the rounding step, because how HubSpot rounds a half is still an open question (section 6). A separate case
for that is a proposal, not part of this build.

**Names and finding them again.** A seeded quote has the title `NB-TEST <case id>`. Its lines are named `NB-TEST <case id> / L<n> <line name>`, where `<n>` is the
line's place in the case. Case ids are fixed text in the data file and never start with `probe`, so no seeded name equals a probe record's name.
`state/seed.json` maps each case id to the quote ID and the line IDs. A run looks in the state file first. If a case is not in it, the run searches for
the exact title once (a record made by an earlier run that died before the state was saved). One hit is adopted. Two hits stop the run and nothing is
written for that case. The state file is saved after every case.

**Writes.** `seed` creates quotes, creates line items, and associates a line item with its quote through the default association
(`PUT /crm/v4/objects/line_items/{id}/associations/default/quotes/{quote id}`). It never updates, archives or deletes a record. A record found by
search or by state is used as it is. Every write is checked first: the title or name must start with `NB-TEST`. A quote is created with an explicit
`hs_currency` (the currency of the case, `EUR` by default), because a quote made without one has a blank `hs_currency` (NOTES.md, run 46664544142). A second run
sends no create and no association. The six probe quotes are never searched for or read.
After each association the step reads it back. The first failure stops the run. Two failed cases in a row also stop it.

Not proven by any probe: the association call (no probe associated anything), and `hs_currency` `EUR` (the account's company currency is USD, and a currency
may need to be enabled first). Both are first-run risks. The step stops on the first error and records the exact reply.

**What compare reads.** For each seeded quote, from `state/seed.json`: the inputs (to detect a value that HubSpot changed), the associated line items,
and the nb_ calculated values. Per line, the 13 line calculations. Per quote, `nb_required_approver`, `nb_route_outcome`, `nb_annual_list`, `nb_annual_net`
and `nb_effective_discount_pct`. It uses GET only.

**What is expected.** The simulator runs the generated formulas on the raw strings that were written, as HubSpot would, and gives all 13 line values and all five quote
values. The Python engine gives outcome and approver for every quote, and the three numbers when the quote reaches the rules. A quote value must agree with every
expected value that exists. A line value is checked against the simulator only (the engine has no line values).

**What counts as a match.**
- `nb_route_outcome` and `nb_required_approver`: exact text.
- Counts, flags, term, billings per year and discount used: exact number. HubSpot returns every value as a string, so `"0.00"`, `"0"` and `"0.0"` are the same number.
- `nb_annual_list`, `nb_annual_net`, `nb_effective_discount_pct`, `nb_line_annual_list` and `nb_line_annual_net`: equal within an absolute difference smaller than half of the rounding
  step. With `rounding_decimals: 2` that is 0.005. Why: both sides round to two decimals, so a correct answer is equal to the cent. HubSpot works in floating point and may
  return `35995.99999999999` or `35996.00`. Float error on these seeded values is far below 0.005 (a double holds about 15 digits, and no seeded value is above 1,000,000).
  A difference of a full step, 0.01, is a mismatch, not noise. That is the size of an exact-half rounding difference, which is what the open question in section 6 is about,
  and it can move a quote across a limit. A tolerance of 0.01 or more would hide it. The tolerance is read from the policy's `rounding_decimals`.
  The unrounded line values are checked with the same rule.
- A value that HubSpot returns but the simulator expects blank, and the reverse, is not a match.

**Waiting and blanks.** HubSpot fills a calculation within seconds on a new record, and a rollup after the lines are associated. The time for a rollup is not measured. Compare reads every
quote and line, then re-reads only those with a value that is blank or not yet equal. At most 6 reads, 15 seconds apart (75 seconds of waiting at most). The numbers are constants in
`step_compare.py`. A value that differs on an early read is re-read too, because a rollup can be half filled. A blank that is still blank at the last read is reported as
"not calculated", never as a mismatch. A value that is present but wrong at the last read is a mismatch. The report lists every quote that was still blank and which values.
Waiting cannot help a record that existed before its property did (NOTES.md: not recalculated in 60 seconds). Seeding after the properties exist avoids that case.

**Two modes, chosen by what exists.** Compare reads the quote property list. If all five quote values exist, the mode is FULL. If any is missing, the mode is LINE-ONLY: only the
13 line values are compared, quote-level values are not read, and the first line of `results/COMPARE.md` says `Mode: LINE-ONLY` with the missing property names.
A missing line calculation is a failure in either mode.

**Report.** `results/COMPARE.md`: first line is the mode. Then exact counts at quote level (matched, mismatched, not calculated, other failures) and at value level.
Then one table row per quote. Then every mismatch with the expected and the actual value, and every quote still blank. Compare writes nothing to HubSpot.

**What counts as a failed comparison.** Any one of: a mismatch on any compared value; any value still blank at the last read; a case missing from the state file; a quote or line that cannot be read;
the lines of a quote not associated with it; an input that HubSpot returns different from what was written; a missing line calculation. The step prints the result and exits with an error when it fails.
A pass needs every seeded quote matched and no other class above zero. A LINE-ONLY pass is not a pass of the quote calculations, and the report says so.

**Open point, switched off: forcing a recalculation.** If a seeded quote is still blank after the last read, a way to force a calculation would be one write: change one input on
that record to another value and back (for example `nb_payment_terms_days`). It is not known whether HubSpot recalculates a property on such a write or whether the record would be
calculated at all. The only record it may touch is a seeded `NB-TEST` quote or line. This is proposed only. It is not implemented, compare has no write path, and a test asserts that compare sends only GET requests.
It should be built only if a real run leaves seeded records blank.
