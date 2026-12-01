# GTM Workflows

Reference builds of go-to-market automations for one fictional company, Nethbrook, a B2B SaaS business. Every company, customer, price and policy in this repo is fictional.

Each folder is one build. It has a design page, the tests and a write-up. Each build starts from a written policy, turns it into logic that can be tested, and only then goes into the CRM. The point is to show the design decisions and the edge cases, not a list of tools.

## Builds

| Build | What it does | Status |
| --- | --- | --- |
| [quote-approval-routing](quote-approval-routing/) | Decides who must approve a sales quote (discount, contract term, payment terms) and explains why | Policy, reference engine and tests done. 25 of 56 HubSpot properties created in the developer test account. The 10 rollups need the HubSpot UI, so the quote calculations, test quotes, comparison and workflow are not done |
