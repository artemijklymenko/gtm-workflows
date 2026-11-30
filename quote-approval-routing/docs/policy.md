# Nethbrook quote approval policy

Nethbrook is a fictional B2B SaaS company. It sells subscriptions in EUR. This page says, in plain words, who has to approve a quote before it can go to a customer.

The numbers on this page are kept in one file, [`policy/approval_policy.yaml`](../policy/approval_policy.yaml). The routing engine reads that file. If this page and the file ever disagree, the file wins and this page needs fixing.

## What can happen to a quote

| Outcome | What it means |
| --- | --- |
| Auto-approved | Everything is inside standard terms. Nobody needs to approve. |
| Approval required | One approver has to sign off: Sales Manager, VP Sales or Finance. |
| Fix and resubmit | Something is missing or entered in the wrong place. The quote goes back to the rep with a message saying what to fix. |
| Deal desk | The quote is outside this policy. A person in RevOps decides. Nothing in this group is ever auto-approved. |

Approvers, lowest to highest: **Sales Manager, VP Sales, Finance**. Three rules look at the quote (discount, contract term, payment terms). Each rule names an approver or nobody. The quote goes to the highest approver any rule names, and the notification lists every rule that asked for approval.

Example: a 22% discount on a 40,000 quote needs Sales Manager. If the same quote has a 36-month term, the term needs VP Sales. The quote goes to VP Sales, and the VP sees both reasons.

## How the numbers are worked out

Only **recurring** line items count in the maths. One-time lines (setup fees, onboarding) are ignored, with one exception: a one-time line with a negative price (a one-time credit) sends the quote to deal desk (see below).

Prices on a line are per billing period, so they are turned into a yearly value first:

| Billing frequency | Billings per year |
| --- | --- |
| Monthly | 12 |
| Quarterly | 4 |
| Annually | 1 |

- **Annual list value** of a line = list unit price x quantity x billings per year
- **Annual net value** of a line = unit price x quantity x billings per year, minus the line discount
- **Effective discount** of the quote = (annual list - annual net) / annual list, as a percentage, using the totals of all recurring lines

Three things follow from this:

1. **A lowered unit price is a discount.** If list is 100 and the rep charges 80, that is 20% off, even when the discount field on the line says 0.
2. **A credit is a discount.** A recurring line with a negative unit price adds nothing to the list value and lowers the net value. A 20,000 credit on a 100,000 quote is a 20% discount. A credit always counts in full: a discount percentage entered on the credit line itself is ignored.
3. **Charging above list is not a problem.** It gives a negative discount, which needs no approval. Note that it also offsets discounts on other lines of the same quote, because the policy looks at the quote as a whole.

Worked example: 100 seats at a list price of 100 per month, sold at 80, plus a 15,000 yearly credit.
Annual list = 100 x 100 x 12 = 120,000. Annual net = 80 x 100 x 12 - 15,000 = 81,000. Effective discount = 39,000 / 120,000 = 32.5%.

### Rounding

Annual list value, annual net value and the effective discount are each rounded to **2 decimals, halves up**, before they are compared with anything. The discount is calculated from the rounded totals. So 10.004% counts as 10.00% (inside "up to 10%") and 10.005% counts as 10.01% (above 10%). What the approver sees is exactly what was compared.

## Checks before routing

These run first, in this order. If a quote fails the first group it goes back to the rep, and the second group is not looked at until it comes back.

### 1. Fix and resubmit

| The quote has... | Message to the rep |
| --- | --- |
| No payment terms | Add payment terms |
| A recurring line with no contract term | Add a term to that line |
| A discount on the quote total | Move the discount to the line items, so the approval maths can see it |

The rep gets every message that applies in one go, not one per attempt.

### 2. Deal desk

| The quote has... | Why a person has to look |
| --- | --- |
| A currency other than EUR | The bands are in EUR |
| No recurring lines | There is no annual value to route on |
| A one-time line with a negative price | A one-time credit is not counted in the maths, so it could hide a discount. A person decides |
| Recurring lines with different terms | The term rule needs one term for the whole quote |
| A recurring line with no list price (missing or 0) that is not a credit | Its discount cannot be measured |
| Payment terms longer than Net 60 | Outside what Finance can approve |
| A 1-month term that does not auto-renew | The policy only covers month-to-month with auto-renew |
| Only credit lines | Annual list value is zero, so there is no discount to calculate |
| A value the engine cannot read | For example text in a number field, a negative quantity, a term that is not a whole number, an unknown billing frequency or line type |
| A value above a sanity limit | A quantity above 1,000,000, or a unit price or list unit price above 10,000,000 (for a credit, its size is what counts). These are treated as typing mistakes or bad imports |

The last row is the safety net. Anything unknown or malformed goes to a person. If the engine itself hits something unexpected, the quote also goes to deal desk.

## Rule 1: discount

Pick the row from the quote's annual list value, then find the column the effective discount falls in. Every "up to" includes the number itself.

| Band | Annual list value | No approval | Sales Manager | VP Sales | Finance |
| --- | --- | --- | --- | --- | --- |
| A | up to 20,000 | up to 10% | above 10%, up to 20% | above 20%, up to 30% | above 30% |
| B | above 20,000, up to 75,000 | up to 10% | above 10%, up to 25% | above 25%, up to 35% | above 35% |
| C | above 75,000 | up to 5% | above 5%, up to 15% | above 15%, up to 30% | above 30% |

## Rule 2: contract term

All recurring lines must have the same term.

| Term | Approver | Why |
| --- | --- | --- |
| Month-to-month (1 month, auto-renew on every line) | Sales Manager | |
| 2 to 11 months | VP Sales | Pilot term, shorter than 12 months |
| 12 months | Nobody | Standard |
| 13 to 23 months | VP Sales | Non-standard term |
| 24 months | Nobody | Standard |
| 25 to 35 months | VP Sales | Non-standard term |
| 36 months | VP Sales | Long price lock |
| More than 36 months | Finance | |

Auto-renew only matters for a 1-month term. A 12-month quote routes the same way with or without it.

## Rule 3: payment terms

| Payment terms | Approver |
| --- | --- |
| Net 30 or shorter | Nobody |
| Net 31 to Net 60 | Finance |
| Longer than Net 60 | Deal desk (see above) |

## Choices made where the policy could be read two ways

In each case the safer reading was taken: a higher approver, or a person at deal desk.

- **1-month term without auto-renew.** Not month-to-month and not a 2 to 11 month pilot. Goes to deal desk.
- **Discount percentage on a credit line.** Ignored, so the credit counts in full.
- **Free recurring line with no list price.** A unit price of 0 is not negative, so the line is not a credit. With no list price its discount cannot be measured. Goes to deal desk.
- **Missing billing frequency on a recurring line.** Treated as a value the engine cannot read (deal desk), not as something for the rep to fix, because the fix-and-resubmit list is deliberately short and fixed.
- **Half-way rounding.** Halves round up, which is the stricter direction for a discount.
- **One-time credits.** Positive and free one-time lines stay ignored. A negative one-time line goes to deal desk, not to an approver, because the policy has no discount tier for it. This is a first-draft rule for the owner to confirm.
- **Number fields that arrive as text** (for example "12" instead of 12). Not converted. Goes to deal desk.
