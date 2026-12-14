# Nethbrook quote approval policy

Nethbrook is a fictional B2B SaaS company. It sells subscriptions in EUR. This page says, in plain words, who has to approve a quote before it can go to a customer.

The numbers and thresholds on this page are kept in one file, [`policy/approval_policy.yaml`](../policy/approval_policy.yaml). The routing engine reads that file. The structure of the rules (three rules, bands with tiers, the checks that run first) is in code, so adding a band or a new check is a code change. If this page and the file ever disagree on a number, the file wins and this page needs fixing.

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
| A quantity of 0 or below | A line must sell some quantity. Quantity must be above 0 |
| A line discount below 0 or above 100 | The line discount is a percentage of the line, so it must be from 0 to 100 (0 and 100 are accepted) |
| A whole number written with a decimal point, such as 30.0 days or 12.0 months | Not converted. Payment terms and contract term must arrive as whole numbers (30, 12). This is what the engine does today. Inside HubSpot a number field holds 30 and 30.0 as the same value, and the HubSpot mapping turns 30.0 into 30 before the engine sees it |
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
| Net 30 or shorter (0 days included) | Nobody |
| Net 31 to Net 60 | Finance |
| Longer than Net 60 | Deal desk (see above) |

Payment terms of 0 days (due on receipt) are accepted and need no approval. Negative payment terms are not (deal desk).

## Choices made where the policy could be read two ways

In each case the safer reading was taken: a higher approver, or a person at deal desk.

- **1-month term without auto-renew.** Not month-to-month and not a 2 to 11 month pilot. Goes to deal desk.
- **Discount percentage on a credit line.** Ignored, so the credit counts in full.
- **Free recurring line with no list price.** A unit price of 0 is not negative, so the line is not a credit. With no list price its discount cannot be measured. Goes to deal desk.
- **Missing billing frequency on a recurring line.** Treated as a value the engine cannot read (deal desk), not as something for the rep to fix, because the fix-and-resubmit list is deliberately short and fixed.
- **Half-way rounding.** Halves round up, which is the stricter direction for a discount.
- **One-time credits.** Positive and free one-time lines stay ignored. A negative one-time line goes to deal desk, not to an approver, because the policy has no discount tier for it. This is a first-draft rule for the owner to confirm.
- **Number fields that arrive as text** (for example "12" instead of 12). Not converted. Goes to deal desk.

## Known gaps

What this policy does not catch, and why it matters. Status is one of: accepted (a deliberate choice), mitigated (reduced elsewhere), open (not solved, needs a decision or more work).

| Gap | Why it matters | Status |
| --- | --- | --- |
| **Deal splitting.** Each quote is judged alone. A rep can split one deal into two quotes that each sit below a band or tier edge. | The approval can be avoided without any single quote looking wrong. | Open. No check across quotes exists. |
| **List price must come from the product catalogue.** The maths trusts the list price on the line. A rep who types list = price shows a 0% discount. | The discount is only as honest as the list price. | Open. HubSpot stores list price in its own field, apart from the editable unit price, but nothing yet fills it from the catalogue or locks it. |
| **A line priced above list offsets discounts on other lines.** The policy looks at the quote as a whole. | A 30% discount on one product can be cancelled by a premium on another, and the quote shows a small discount. | Accepted. It is stated in this policy, and the approver sees the totals. |
| **Bands use annual list value, not total contract value.** A 36-month deal is sized like a 12-month one. | A large multi-year commitment gets the same discount tiers as a one-year deal of the same yearly size. | Open. Owner decision (DESIGN.md section 7). |
| **Band cliffs.** An annual list value of 75,000 is band B and 75,000.01 is band C, with different tiers. | One cent can change who approves. | Accepted. Any band edge works this way. Exact decimal maths and rounding to cents make each edge predictable, and the tests sit on every edge. |
| **A recurring credit counts for every year of the term.** A credit is treated as a yearly amount. | A credit meant to be given once overstates the discount. | Accepted. It errs safe: the quote goes to a higher approver, never a lower one. |
| **Payment terms look only at days, not billing frequency.** Net 30 on a monthly invoice and Net 30 on a multi-year prepayment look the same. | The cash effect of the terms differs a lot between the two. | Open. |
| **Month-to-month needs a lower approver than a 2 to 11 month pilot.** Month-to-month needs Sales Manager, a short fixed term needs VP Sales. | A shorter commitment gets a lighter approval than a slightly longer one, which can look backwards. | Open. This is a first-draft choice and waits for the owner's decision. |
| **One approval ladder, and the highest approver replaces the others.** Each rule names an approver, and the quote goes to the highest one (Sales Manager, then VP Sales, then Finance). The lower approvers are named in the reasons but do not see the quote. | A 28% discount in band B (VP Sales) combined with Net 45 payment terms (Finance) goes to Finance alone, and sales leadership never sees the discount. An alternative is to send each rule to its own approver in parallel. | Open. Owner decision (DESIGN.md section 7). |
| **The Sales Manager's discount limit is higher in the middle band than in the smallest.** Sales Manager approves up to 20% in band A (annual list value up to 20,000), up to 25% in band B (above 20,000, up to 75,000) and up to 15% in band C (above 75,000). VP Sales limits are 30%, 35% and 30%. | A rep gets a larger discount past the Sales Manager on a 20,001 deal than on a 20,000 one, and the limit then falls again above 75,000. The shape can look backwards. | Open. A first-draft choice that waits for the owner's decision (DESIGN.md section 7). |
| **No upper cap on discount.** Anything above the top tier goes to Finance, including 100%. | Finance is the last stop and sees the number, but nothing says "too high, refuse". | Accepted for now. Finance decides. |
