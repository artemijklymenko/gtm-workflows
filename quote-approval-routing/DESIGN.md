# HubSpot design: Nethbrook quote approvals

Status: design written before the build. The formula generator is built and tested offline. Nothing is created in HubSpot yet: the `HUBSPOT_TOKEN` secret was missing (see hubspot/BUILD_LOG.md). Facts marked "open" are not verified.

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
  F -->|Sales Manager, VP Sales or Finance| H[Add approval step, then start approval flow]
  F -->|fix and resubmit| I[Back to rep with the message]
  F -->|deal desk| J[Deal desk review]
  F -->|blank or anything else| J
  H --> K[Approver decides]
  J --> K
  K --> L[Rep is notified]
  G --> L
  I --> L
```

The workflow is the one HubSpot generates for quote approvals. It only branches on `nb_required_approver`.

## 3. Decisions and why

- **Native HubSpot fields.** Calculated properties on line items, rollups onto the quote, calculated quote properties. A CRM admin can read and fix fields. Code hidden in a workflow is harder to maintain.
- **One field drives the workflow.** `nb_required_approver` holds one of: none, sales_manager, vp_sales, finance, fix_and_resubmit, deal_desk. `nb_route_outcome` holds the engine's outcome name. A policy change changes field formulas, never the workflow.
- **Formulas are generated from the YAML.** A script writes every formula. Thresholds are not typed by hand. Changing a number means editing the YAML and re-running the script. Changing the structure (a new band or check) also means changing code. A test fails if the generated formulas are out of date.
- **The Python engine is the reference.** Every test quote in HubSpot is also run through the engine from the same raw values. The two answers are compared field by field.
- **Fail closed.** Any unknown, blank or unreadable input routes to deal desk. A blank `nb_required_approver` never auto-approves. The workflow's default branch is deal desk.
- **Highest approver wins.** Each rule names an approver. The quote goes to the highest one. Per-rule result fields show a human why.
- **Quote totals are not trusted.** HubSpot totals can include fees and taxes. The maths uses stored list price, unit price, quantity, discount and billing frequency from each line.

## 4. What breaks first, and the guard

| Risk | Guard or check |
| --- | --- |
| Calculated fields lag when the rep submits | Compare script polls and reports fill time. Workflow waits, then re-checks that `nb_route_outcome` is not blank. |
| Rep edits a line's unit price | List price is stored apart on the line (`nb_list_unit_price`). Lower price counts as discount. |
| Quote-level discount or fees hide in totals | Totals are never used. A quote-level discount sends the quote back to the rep. |
| Rounding differs at exact thresholds | Test quotes sit on each edge. Compare checks the rounded list, net and discount. Exact-half case is open. |
| Policy drifts between YAML and HubSpot | Generated formulas plus a test that fails when stale. |
| Lines with mixed terms | Mixed terms route to deal desk. A test quote covers it. |
| Payment terms missing | Routes to fix and resubmit. A test quote covers it. |
| Quote made outside the quote tool, totals blank | Blank inputs route to deal desk. Run-time check: outcome field must not be blank. |
| Field is renamed or deleted in the portal | Compare run reads each field and fails on a missing one. |

## 5. What was cut and why

- **Python engine in a workflow custom-code action.** It would give one implementation instead of two. Cut because: it needs an extra paid hub tier in a real account; policy hidden in code is harder for a CRM admin to maintain than fields; it needs another secret inside HubSpot; and it adds a runtime that can fail at approval time.
- **Slack notifications.** HubSpot's own approval notifications are enough for the demo.
- **Multi-user approver mapping.** The sandbox has one user. Every approver role maps to that user with a different message. No users are created or invited.

## 6. Open questions (not yet verified)

- Can a custom calculated quote property be used in a branch of HubSpot's generated approval workflow?
- Can rollup properties be created through the API, or only in the UI?
- How does HubSpot round an exact half (for example 10.005)? Does it match halves up?
- How long do calculated and rollup fields take to fill after a line change?
- Does the API formula grammar accept `round_nearest` and `round_down`? The docs list them only for the UI grammar (hubspot/NOTES.md).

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
