# Quote approval routing

**From my work.** I implemented Salesforce CPQ from scratch and ran the deal desk on it, and have worked with HubSpot Quotes at two companies. With CPQ, quotes went from days to same day and approvals from days to under 24 hours, with fewer pricing errors.

## What this does for a revenue team

Quotes wait for approval because reps do not know who must approve them, and a wrong route means a wrong discount reaches a customer. This build turns a written approval policy for a fictional company, Nethbrook, into one tested decision for each quote: who approves it and why, or what the rep must fix first. Reps, approvers and the deal desk would all work from the same answer.

## In short

- Rule: three rules (discount, contract term, payment terms) each name an approver or nobody. The quote goes to the highest approver any rule names: Sales Manager, then VP Sales, then Finance.
- Boundary: discount bands end at 20,000 and 75,000 annual list value. Net 30 or less needs nobody, Net 31 to 60 needs Finance, and over Net 60 goes to deal desk. Blank, unreadable or absurdly large values go to deal desk, never to auto-approval.
- Decision for a team: one ladder where the highest approver wins, or each rule to its own approver in parallel. Whether the Sales Manager limit should be 20% in band A, 25% in band B and 15% in band C. Whether a one-time credit goes to deal desk, as it does here.
- Result on the synthetic data: 65,772 generated quotes gave 1,137 auto-approved, 30,131 needing approval, 11,251 sent back to the rep and 23,253 to deal desk, with 0 mismatches against a second implementation. In a HubSpot developer test account, 44 of 44 seeded quotes matched the engine.

## The workflow on one page

```mermaid
flowchart TD
  A[Rep builds quote] --> B["Line and quote fields calculate<br/>(HubSpot calculated fields)"]
  B --> C["One field is set: Required approver"]
  C --> D{What does it say?}
  D -->|none| E[Auto-approved]
  D -->|"Sales Manager, VP Sales or Finance"| F[Approval request goes to that approver]
  D -->|fix and resubmit| G[Back to the rep with what to fix]
  D -->|"deal desk, or blank"| H[Deal desk decides]
  F --> I[Approver decides]
  H --> I
  E --> J[Rep is told the outcome]
  G --> J
  I --> J
```

The approval workflow would read only that one field. It is a design only and is not built, by decision.

## What it found

- A negative one-time line hid a discount: a quote with a one-time credit auto-approved at "0% discount". It now goes to the deal desk. This rule change would need the deal desk to confirm it.
- A wrong approver name in a reason passed all 164 tests that existed at the time until an independent review caught it. The tests now check the exact reason text.
- Two implementations of the policy disagreed on absurdly large values (a quantity of 1e30), so sanity limits now apply in both and in the CRM formulas.
- The live CRM test account treated blank inputs differently from the design. In the simulator, 31 of 63,954 grid quotes then gave a wrong answer. Every comparison now checks that a value is present first.
- HubSpot refuses a negative line item price, so the 4 credit cases could not be seeded. Credit rules are covered by the engine and the simulator only.
- The first compare passed 43 of 43 but read only five quote values, so 8 of 10 rollups were checked only through their effect on the approver. A read-only check of all 10 rollups was added.

## Limits

- A reference build. It is not a finished CRM integration, and it is not a general pricing engine.
- Every company, price and policy here is fictional.
- The approval workflow is a design and is not built, by decision. The calculated fields ran in a HubSpot developer test account, and credit lines could not be tested there.
- The engine and the second implementation were written from the same reading of the policy. If both misread it the same way, they agree and are both wrong.
- Deal splitting across band edges is not caught, because each quote is judged alone. List price must come from the product catalogue, and bands use annual list value, not total contract value.
- There is one approval ladder and the highest approver replaces the others. The Sales Manager limit rises and then falls with deal size. Both are open decisions.

## In a real stack

In HubSpot the policy decision would run as calculated properties on quotes and line items, with the approver named in one result field. That part was tested in a developer test account. In Salesforce the same rule would be CPQ approval rules. An approval workflow would read only that field and route the request. Revenue operations, the deal desk and finance would own the policy file.

## Run it

```
python workflows/quote-approval-routing/scripts/exhaustive_check.py
python -m pytest workflows/quote-approval-routing -q
```

The check run prints totals and compares every generated quote with the second implementation. Nothing here contacts HubSpot.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [docs/policy.md](docs/policy.md), [hubspot/STATUS.md](hubspot/STATUS.md), [hubspot/BUILD_LOG.md](hubspot/BUILD_LOG.md)
