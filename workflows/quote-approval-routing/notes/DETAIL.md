The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

Quotes wait for approval because reps do not know who must approve them, and a wrong route means a wrong discount reaches a customer. This build turns a written approval policy for a fictional company, Nethbrook, into one tested decision for each quote: who approves it and why, or what the rep must fix first. Reps, approvers and the deal desk would all work from the same answer.

## In short

- Rule: three rules (discount, contract term, payment terms) each name an approver or nobody. The quote goes to the highest approver any rule names: Sales Manager, then VP Sales, then Finance.
- Boundary: discount bands end at 20,000 and 75,000 annual list value. Net 30 or less needs nobody, Net 31 to 60 needs Finance, and over Net 60 goes to deal desk. Blank, unreadable or absurdly large values go to deal desk, never to auto-approval.
- Decision for a team: one ladder where the highest approver wins, or each rule to its own approver in parallel. Whether the Sales Manager limit should be 20% in band A, 25% in band B and 15% in band C. Whether a one-time credit goes to deal desk, as it does here.
- Result on the synthetic data: 65,772 generated quotes gave 1,137 auto-approved, 30,131 needing approval, 11,251 sent back to the rep and 23,253 to deal desk, with 0 mismatches against a second implementation. In a HubSpot developer test account, 44 of 44 seeded quotes matched the engine. The approval workflow is a design only.

## Limits

- A reference build. It is not a finished CRM integration, and it is not a general pricing engine.
- Every company, price and policy here is fictional.
- The approval workflow is shown as a design and is not built, by decision. The calculated fields ran in a HubSpot developer test account, and credit lines could not be tested there (see Status).
- Terms are explained in the [glossary](../../../docs/GLOSSARY.md).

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

The approval workflow would read only the one field. A policy change changes the fields, not the workflow. This diagram is a design. The workflow is not built, by decision: the build stops at the calculated fields (see Status below).

## What it found

- A negative one-time line hid a discount: a quote with a one-time credit auto-approved at "0% discount". It now goes to the deal desk. This is a rule change that would need the deal desk to confirm it.
- A wrong approver name in a reason passed every test until an independent review caught it. The tests now check the exact reason text and the approver each reason names.
- Two implementations of the policy disagreed on absurdly large values, so sanity limits now apply in both, in the test grid and in the HubSpot formulas.
- The live HubSpot account treated blank inputs differently from what the design assumed. Every comparison now checks that a value is present before using it.
- HubSpot refuses a negative line item price, so credits cannot be entered that way at all. This is a policy question for the team.

Details, in order: [What breaks, and how it was found](#what-breaks-and-how-it-was-found) and [CHANGELOG.md](../notes/CHANGELOG.md).

## Status

- Built and tested: the written policy, a Python reference engine, the test suite (308 tests) and 56 HubSpot field definitions generated from the policy and checked in an offline simulator.
- Ran in a HubSpot developer test account: all 56 properties exist, and 44 seeded test quotes read back from HubSpot matched the engine (44 of 44, 1,325 of 1,325 values).
- Shown as a design, not built, by decision: the approval workflow that would read the one result field. The scope of this build ends at the calculated fields. Credit lines could not be tested in HubSpot, because it refuses a negative line item price.

The detailed HubSpot status, with the leftovers in the test account, is in [hubspot/STATUS.md](../hubspot/STATUS.md).

## The policy in brief

Full text: [docs/policy.md](../docs/policy.md). Numbers: [policy/approval_policy.yaml](../policy/approval_policy.yaml).

Checks run first. Anything the rep can fix (no payment terms, a recurring line with no term, a discount on the quote total) goes back to the rep. Anything outside the policy goes to deal desk: another currency, mixed terms, a missing list price, payment terms past Net 60, values that cannot be read or are absurdly large, a negative one-time line.

Then three rules each name an approver or nobody. The quote goes to the highest approver any rule names (Sales Manager, then VP Sales, then Finance).

| Rule | What it looks at | Examples |
| --- | --- | --- |
| Discount | Effective discount against a band chosen by annual list value (up to 20,000, up to 75,000, above) | 22% on a 40,000 quote: Sales Manager. Above 35% in that band: Finance |
| Contract term | Months, and auto-renew for 1 month | 12 or 24 months: nobody. 2 to 11 months or 36 months: VP Sales. Over 36: Finance |
| Payment terms | Days | Net 30 or less: nobody. Net 31 to 60: Finance. Over 60: deal desk |

Only recurring lines count. A lowered unit price and a negative recurring line (a credit) both count as discount. Amounts and percentages are rounded to 2 decimals, halves up, before any comparison.

## Design decisions and why

More detail in [DESIGN.md](../DESIGN.md).

- One field drives the workflow. `nb_required_approver` holds the answer. The workflow has one branch point, so it stays simple and a policy change never edits it.
- The numbers and thresholds live in one config file. Bands, tiers, terms and payment days are in a YAML file. The structure of the rules is in code, so adding a band or a new check is a code change.
- HubSpot formulas are generated from that file. No threshold is typed into a CRM formula by hand, and a test fails if the generated file is out of date, so the CRM cannot drift from the policy.
- A tested reference engine. The Python engine applies the same policy. The CRM result is meant to be compared with it, quote by quote.
- Fail closed. Anything unknown, blank or unreadable goes to deal desk. A blank approver never auto-approves. If the engine itself errors, the quote goes to deal desk.
- Highest approver wins. Each rule names one approver and the highest is used. The reasons list every rule that asked, so the approver sees why.
- Exact decimals, not floats. Money and percentages are exact decimals, so a threshold is never decided by float noise.

## What breaks, and how it was found

The change log has the details and the test numbers: [CHANGELOG.md](../notes/CHANGELOG.md).

- Float maths at exact edges. A quote with exactly a 10% discount works out as 10.000000000000007% in ordinary floats, which would tip it above the "up to 10%" line. Pinned by a hand-written test. Changed: the engine uses exact decimals and rounds before comparing.
- A wrong approver label in a reason passed every test. An independent review changed the payment-terms reason to name the discount rule's approver. All 164 tests that existed at the time and the full grid still passed. Caught by the reviewer, not by the suite. Changed: exact-text reason tests and a check on every generated quote that each reason names its own rule's approver.
- Huge values made the two implementations disagree. A quantity of 1e30 made the engine fail with an internal error while the independent second implementation approved the quote. Caught by the review. Changed: sanity limits in the policy file (quantity 1,000,000, price 10,000,000), applied in both implementations, the test grid and the HubSpot formulas.
- A negative one-time line hid a discount. One-time lines were ignored, so a 40,000 quote with a one-time credit of 8,000 auto-approved with "discount 0%". Caught by the review. Changed: such a quote now goes to deal desk. This is a rule change that would need the deal desk to confirm it.
- A test filter, not a formula, caused the first simulator mismatch. In the first full run of the generated formulas against the engine, 1 quote differed. In Python, `1 == True`, so the test let an integer through as a checkbox value. Fixed in the test.
- A deliberate bug that a thin sample missed. Changing `<= 10` to `< 10` in the generated discount formula was not caught by the sampled grid slice but was caught by the edge test, so both tests stay.
- The first CRM runs failed on a missing dependency, then on a missing secret. Run 1 stopped with `ModuleNotFoundError: No module named 'requests'`. Run 2 stopped with `HUBSPOT_TOKEN is not set`. After the secret was added, ping succeeded. Details in [hubspot/BUILD_LOG.md](../hubspot/BUILD_LOG.md).
- The result files of the first live run were never committed. The commit-back step passed three folder names to `git add`, two of which did not exist yet, so git added nothing and the `|| true` hid it. Changed: each folder is added only if it exists.
- A blank input did not behave as designed. The design assumed a blank in a condition counts as false, so the else branch runs. The live account returned blank for the whole `if`. In the simulator, 31 of 63,954 grid quotes then gave a wrong answer, including a blank line kind that approved a quote the engine sends to deal desk. Changed: every comparison sits behind an `is_present` check (CHANGELOG D2).
- The API refused the first formulas. `else ... endif` gave a `ParserException` (D1). A bare reference to a text calculation gave `String is not compatible with input type: BigDecimal` (D3). `is_present(x)` on a select or checkbox was false even when set (D2). Each was found in a live run, fixed in the generator and pinned by a test.
- Rollups (quote fields that total up, or take the highest or lowest of, line item values) cannot be created through the API: `Invalid input JSON ... Enum type must be one of: [calculation_equation, checkbox, ...]`. They were created in the HubSpot UI. The API shows their type and group but not their aggregation or source property, so the sources were proven by values (`hubspot/results/ROLLUP_CHECK.md`).
- HubSpot refuses a negative line item price. The first seed run failed 4 cases with `Price: '-15000' was not valid (must not be negative)`. A probe showed that updating a line to a negative price fails the same way. The credit cases cannot be seeded, so the credit rules are covered by the engine and the simulator only. A policy question follows for the team: credits cannot be entered as a negative price in HubSpot at all.
- A check that looks complete was not. The first compare passed 43 of 43 but read only five quote values, so 8 of 10 rollups were checked only through their effect on the approver. A separate read-only check of all 10 rollups was added. It also showed that two rollups cannot be told from a wrong source with the seeded data.

## What was cut and why

- Running the engine inside a CRM custom-code step. One implementation instead of two, but it needs a higher paid tier, hides policy in code that a CRM admin cannot easily read, needs another secret inside HubSpot, and adds a runtime that can fail at approval time.
- Chat notifications. HubSpot's own approval notifications are enough for a demo.
- Mapping approver roles to separate users in the sandbox. The sandbox has one user, so every role would map to that user. No users are created.

## Known gaps in the policy

Stated plainly in [docs/policy.md](../docs/policy.md#known-gaps), each marked accepted, mitigated or open. In short:

- Deal splitting across band edges is not caught, because each quote is judged alone (open).
- List price must come from the product catalogue. A rep who types list equal to price shows 0% discount (open).
- Bands use annual list value, not total contract value, so a 36-month deal is sized like a 12-month one (open).
- Payment terms look only at days, not billing frequency (open).
- Month-to-month needs a lower approver than a 2 to 11 month pilot. This is a first-draft choice awaiting a decision (open).
- There is one approval ladder and the highest approver replaces the others: a 28% discount in band B (VP Sales) with Net 45 terms (Finance) goes to Finance alone (open).
- The Sales Manager's discount limit is 20% in band A, 25% in band B and 15% in band C, so it rises and then falls with deal size (open).
- A line priced above list offsets discounts on other lines, band edges are cliffs, a recurring credit counts for every year of the term, and there is no cap on discount above the top tier (accepted).

The open decisions are listed in [DESIGN.md](../DESIGN.md) section 7.

## How it is tested

308 tests pass. They run on every push in GitHub Actions.

- Scenario tests (83): hand-written quotes for each outcome, each pre-check and each kind of bad input, plus the nine example files.
- Boundary tests (77): every band edge and threshold, exactly at it, just below and just above, with the expected answers written out as literal values.
- Reason tests (17): exact text for each kind of reason, and the label each reason must carry.
- Generated grid (9 tests, plus a full run by script): 65,772 quotes (1,137 auto-approved, 30,131 approval required, 11,251 fix and resubmit, 23,253 deal desk). Each goes through the engine and through a second implementation (the oracle: a separately written version of the rules, used only to check the first), and the answers are compared. The oracle shares no code with the engine, does not read the YAML, and has every policy number written in as a literal. Result: 0 mismatches. In 65,772 quotes no quote hit the engine's internal error path.
- HubSpot formulas (20 tests): the generated formulas, run in an offline simulator that follows the blank and grammar rules read from HubSpot, give the same outcome as the engine. They include one-blank-field variants of every example quote and checks on the grammar the API accepted.
- HubSpot build steps (97 tests): the seed, compare, rollup-check and create-properties steps, the seed case list and the account check in `hubspot/client.py` (24 tests: missing or empty variable, missing token, wrong account ID, wrong account type, failed read), run against fake HubSpot clients. No test calls HubSpot.
- Doc tests (5): the page order, its first-screen limits and opener wording, and the short page shape.

Limit of the grid check: the engine and the oracle were written from the same reading of the policy. If both misread it the same way, they agree and are both wrong. The hand-written boundary tests are the protection against a shared misreading. The simulator proves the formula logic. HubSpot accepted all 56 generated properties and matched the engine on 44 seeded quotes (see Status). The 4 credit cases were not tested there. One exact-half rounding case matched; that is one case.

Deliberate-breakage checks, to show the tests can fail:

- Seven wrong policies (for example band A ending at 20,001, or Net 31 needing nobody) are each applied to a copy of the policy. The grid must notice each one. It does.
- The reviewer's wrong-label breakage, applied to a scratch copy of the final code: 6 tests fail and the grid reports 11,794 mismatches. The same breakage against the suite as it was before the review: 164 tests pass, nothing fails.

## Run it yourself

From this folder:

```
pip install -r requirements.txt
python -m pytest -q
python scripts/exhaustive_check.py
python hubspot/render_formulas.py --check
python scripts/route_example.py examples/quotes/02_sales_manager_discount.json
```

`render_formulas.py` without `--check` rewrites `hubspot/generated/property_definitions.json` from the policy file. Nothing in these commands contacts HubSpot.

## Running the HubSpot steps

Everything above runs offline. The live steps run only through the GitHub Actions workflow `hubspot-sandbox`, from the branch `hubspot-sandbox`, and only against a HubSpot developer test account.

1. Add two repository secrets (Settings, Secrets and variables, Actions): `HUBSPOT_TOKEN` (a private app token for the developer test account) and `HUBSPOT_PORTAL_ID` (the account ID of that same account).
2. On the branch `hubspot-sandbox`, list one step in `hubspot/run_request.yaml` (`steps: [ping]`, then `discover`, `create_properties`, `rollup_check`, `compare`) and push. A push that touches `hubspot/` starts the workflow. A push to `integration` or `main` never does.
3. The scripts stop before changing anything unless both checks hold: the account ID equals `HUBSPOT_PORTAL_ID`, and HubSpot reports the account type `DEVELOPER_TEST`. If `HUBSPOT_PORTAL_ID` is missing or empty, nothing is contacted at all. The account type rule is fixed in `hubspot/client.py`; no setting changes it.
4. The workflow commits the result files (`discovery/`, `results/`, `state/`) back to the branch. `steps: []` makes a run contact nothing.
