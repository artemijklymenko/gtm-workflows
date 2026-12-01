# HubSpot design: Nethbrook quote approvals

Status: design written before the build, amended on 2026-12-01 after live probes (section 8). The formula generator is built and tested offline. In the developer test account, 25 of 56 properties exist. The 10 rollups cannot be created through the API and need the UI, so the 21 quote calculations that read them do not exist yet. No workflow exists. Facts marked "open" are not verified.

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

Planned, not built: this whole workflow. No workflow exists in HubSpot yet. The design is that it is the one HubSpot generates for quote approvals and only branches on `nb_required_approver`.

## 3. Decisions and why

Each item says what exists in the repo today and what is planned.

- **Native HubSpot fields.** Calculated properties on line items, rollups onto the quote, calculated quote properties. A CRM admin can read and fix fields. Code hidden in a workflow is harder to maintain. Built: the property definitions (56) in `hubspot/generated/property_definitions.json`. Created in HubSpot: 25 (inputs, line item calculations, 6 quote calculations). Blocked: the 10 rollups (the API refuses them; UI needed) and the 21 quote calculations that read them.
- **One field drives the workflow.** `nb_required_approver` holds one of: none, sales_manager, vp_sales, finance, fix_and_resubmit, deal_desk. `nb_route_outcome` holds the engine's outcome name. A policy change changes field formulas, never the workflow. Built: both fields are defined and tested in the offline simulator. Planned: the workflow that reads them.
- **Formulas are generated from the YAML.** A script writes every formula. Thresholds are not typed by hand. Changing a number means editing the YAML and re-running the script. Changing the structure (a new band or check) also means changing code. A test fails if the generated formulas are out of date. Built and tested.
- **The Python engine is the reference.** Built: the simulator runs the generated formulas and a test compares them with the engine on the examples, a slice of the grid and every rule edge. Planned: running each test quote in HubSpot from the same raw values and comparing the two answers field by field. No compare script and no test quotes exist in HubSpot yet.
- **Fail closed.** Any unknown, blank or unreadable input routes to deal desk. A blank `nb_required_approver` never auto-approves. Built: the formulas and tests for blank inputs, in the simulator only. The live account showed that a blank in a comparison blanks the whole `if` (it does not count as false), so each comparison is written behind an `is_present` check (section 6, CHANGELOG D2). The formulas that read rollups have not run in HubSpot. Planned: the workflow's default branch is deal desk, and a blank `nb_required_approver` is treated as deal desk.
- **Highest approver wins.** Each rule names an approver. The quote goes to the highest one. Per-rule result fields show a human why. Built in the engine and the formulas.
- **Quote totals are not trusted.** HubSpot totals can include fees and taxes. The maths uses stored list price, unit price, quantity, discount and billing frequency from each line. Built in the engine and the formulas.

## 4. What breaks first, and the guard

Status: Built means it exists in the repo and is tested offline. Planned means it is not built yet.

| Risk | Guard or check | Status |
| --- | --- | --- |
| Calculated fields lag when the rep submits | A compare script polls and reports fill time. The workflow waits, then re-checks that `nb_route_outcome` is not blank. | Planned. No compare script or workflow exists. Probe: a calculation on a new record filled within seconds; a record that existed before the property was not recalculated in 60 seconds. |
| Rep edits a line's unit price | List price is stored apart on the line (`nb_list_unit_price`). Lower price counts as discount. | Built (engine and formulas). |
| Quote-level discount or fees hide in totals | Totals are never used. A quote-level discount sends the quote back to the rep. | Built (engine and formulas). |
| Rounding differs at exact thresholds | Test quotes sit on each edge in the offline tests. In HubSpot, the compare would check the rounded list, net and discount. Exact-half case is open. | Edge tests built. HubSpot compare planned. |
| Policy drifts between YAML and HubSpot | Generated formulas plus a test that fails when stale. | Built for the generated file. Drift inside HubSpot is not checked yet. |
| Lines with mixed terms | Mixed terms route to deal desk. | Built. Covered by the engine tests. A test quote in HubSpot is planned. |
| Payment terms missing | Routes to fix and resubmit. | Built. Covered by the engine tests. A test quote in HubSpot is planned. |
| Quote made outside the quote tool, totals blank | Blank inputs route to deal desk. The workflow also checks that the outcome field is not blank. | Formulas built and tested in the simulator for one blank field at a time. Not run in HubSpot yet. Workflow check planned. |
| Field is renamed or deleted in the portal | The compare run reads each field and fails on a missing one. | Planned. No compare script exists. |

## 5. What was cut and why

- **Python engine in a workflow custom-code action.** It would give one implementation instead of two. Cut because: it needs an extra paid hub tier in a real account; policy hidden in code is harder for a CRM admin to maintain than fields; it needs another secret inside HubSpot; and it adds a runtime that can fail at approval time.
- **Slack notifications.** HubSpot's own approval notifications are enough for the demo.
- **Multi-user approver mapping.** The sandbox has one user. Every approver role maps to that user with a different message. No users are created or invited.

## 6. Open questions (not yet verified)

Answered by the live probe on 2026-12-01 (details in hubspot/NOTES.md):

- Does a blank input count as false in a condition? No. A blank comparison blanks the whole `if`. The formulas were changed (CHANGELOG D2). Answered.
- Can rollup properties be created through the API? No. The `fieldType` enum refuses `calculation_rollup`. Answered. The 10 rollups need the UI.
- Does the API formula grammar accept `round_nearest` and `round_down`? Yes, with values read back. Answered.
- Do quotes and line items accept calculation properties? Yes. Answered.

Still open:

- Can a custom calculated quote property be used in a branch of HubSpot's generated approval workflow? Not tried.
- How does HubSpot round an exact half (for example 10.005)? Not tried.
- How long do rollup fields take to fill after a line change? Not tried. No rollup exists.
- What does a sum, min or max rollup give for a quote with no lines? Not tried.

## 7. Decisions for Artem to confirm

- The policy numbers in the YAML are a first draft. Please review them.
- The approver roles: Sales Manager, VP Sales, Finance, Deal Desk.
- Should Finance be a second sequential step instead of "highest wins"? Today a quote that needs VP Sales and Finance goes to Finance only.
- Month-to-month versus pilot: month-to-month (Sales Manager) needs a lower approver than a 2 to 11 month fixed term (VP Sales). Is that intended? It was a first-draft choice.
- Bands on annual list value or on total contract value? Today a 36-month deal is sized like a 12-month one.
- Deal splitting: quotes are judged one at a time, so a deal split into two quotes can stay below a band or tier edge. Is that acceptable, or should related quotes be added up?
- List price source: the policy trusts the list price on the line. Should it be filled from the product catalogue and locked?
- One-time credits: a one-time line with a negative price now sends the quote to deal desk (`one_time_credit`). Before, one-time lines were ignored completely, so a one-time credit hid a discount and the quote could auto-approve. Is deal desk the right place, or should the credit count as a discount for the bands? Positive one-time lines stay ignored.
- Sanity limits on line values: a quantity above 1,000,000, or a unit price or list unit price above 10,000,000 (by size, for credits too), goes to deal desk as malformed input. The numbers are first-draft guesses and sit in the YAML. Please confirm or change them.

## 8. Amendments

### 2026-12-01: create the properties (step 4), before it runs

What will be created in the developer test account, and why:
- The property group `nb_approval` already exists on quotes and line items (made by the probe). The step checks and keeps it.
- Custom inputs: 4 on line items (`nb_line_kind`, `nb_list_unit_price`, `nb_term_months`, `nb_auto_renew`) and 2 on quotes (`nb_payment_terms_days`, `nb_quote_discount_pct`). Select and checkbox options are sent as label and value objects, as the probe showed the API wants them.
- Calculated properties from `generated/property_definitions.json`, in dependency order. A property is created only when every `nb_` property its formula reads already exists.
- Rollups cannot be created through the API: the `fieldType` enum refuses `calculation_rollup` (probe round 1). The 10 rollups are listed in `results/ROLLUPS_TO_CREATE_IN_UI.md` for someone to create in the HubSpot UI. The quote calculations that read them are not created until the rollups exist. Running the step again after that creates them. No other route is tried.
- The step is safe to run twice. An existing property with the same definition is left alone. One that differs is updated through the API. A property whose type differs is reported and not touched.
- A state file `state/properties.json` lists what exists after the run.

Why this order: one step at a time, so that a failure points at one change. Quote calculations come last because they depend on everything else.
