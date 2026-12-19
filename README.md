# GTM Workflows

[![tests](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml)

**Artem Klymenko.** GTM systems and revenue operations lead with 9+ years in B2B SaaS. I run deal desk and quote-to-cash, support sales leadership on GTM planning and forecasting, and build the CRM and AI automation underneath. [LinkedIn](https://linkedin.com/in/artemijklymenko)

This repository is personal work: 24 revenue operations builds that can be read and run, all on one invented B2B software company with made-up data. They cover lead routing, forecasting, deal desk, quote to cash, planning, pay and AI agents with approval steps.

## Results from my roles

- **Deal desk.** Implemented Salesforce CPQ from scratch: quotes from days to same day, approvals from days to under 24 hours.
- **Quote to cash.** Automated invoicing from Salesforce into finance, from about two weeks to 48 hours.
- **GTM stack.** Consolidated Salesforce and HubSpot into one HubSpot instance and cut tooling costs by about 65%.
- **AI qualification.** First touch on inbound leads from about two days to the same day, and 3 to 5 hours a week saved per rep across 10 to 25 reps.
- **Target-account outbound.** About 500 accounts: account qualification 60% faster, and 24% of discovery calls sourced.
- **Planning.** Supported the CEO and Head of Sales on the annual plan: quotas, capacity, territories and forecasting.

**Stack I work in:** HubSpot (Quotes, Breeze), Salesforce and Salesforce CPQ, Apollo, Clay, ZoomInfo, Gong, Slack, Metabase on BigQuery, Looker Studio, Make, and the Claude and OpenAI APIs.

**In this repo:** Python, SQL, n8n, GitHub Actions and a HubSpot developer test account.

## Where to look

- **30 seconds.** The results above, and the map below of what is built here.
- **5 minutes.** One file from the Start here table. For deal desk, open the approval policy. For revenue operations, open the forecast review pack.
- **Longer.** `make install`, then `make test` runs more than 5,000 tests. [How this is made](docs/HOW-IT-IS-MADE.md) explains the method.

```mermaid
flowchart LR
    PLAN["Plan the year<br/>3 builds"] --> FIND["Find and qualify<br/>5 builds"] --> SELL["Run the pipeline<br/>4 builds"] --> CLOSE["Quote and contract<br/>2 builds"] --> CASH["Bill and collect<br/>3 builds"] --> KEEP["Keep and grow<br/>3 builds"]
    BASE["Underneath all of it: data quality, stack audit and AI agent controls<br/>4 builds"] -.-> SELL
```

Every build by name is on [the map](docs/MAP.md).

## Start here

Five builds to open first. They cover the deal desk, the forecast, the link to finance, a target-account play that is also built in n8n, and an AI agent that works on the CRM. The last column is the one file to open in each.

<!-- catalogue:start -->

| Build | The question it answers | What it does | Open this |
| --- | --- | --- | --- |
| [Quote approval routing](workflows/quote-approval-routing/) | Who must approve a sales quote, and why? | Turns the written discount and credit approval policy into one tested decision that names the approver and the reason, with matching CRM formulas. | [The approval policy](workflows/quote-approval-routing/docs/policy.md) |
| [Forecast and pipeline](workflows/forecast-and-pipeline/) | What should the quarter forecast say, and which deals need review? | Backtests weighted forecast methods against the reps' own Commit call, and flags open deals that need a manager's review. | [Forecast review pack](workflows/forecast-and-pipeline/reports/REVIEW_PACK.md) |
| [Deal to invoice](workflows/deal-to-invoice/) | What happens when the link between a closed deal and finance breaks? | Sends closed deals to finance only when the billing details are ready, queues fixes for the rest, and reconciles what finance received. | [Runbook for a stopped sync](workflows/deal-to-invoice/reports/RUNBOOK.md) |
| [Outbound org maps](agents/outbound-org-maps/) | Who is on the buying committee at each target account, who is missing, and who should be contacted first? | Maps the buying committee of each target account, plans the first three contacts and drafts openers that wait for approval. The same play is also built as an n8n workflow. | [The n8n workflow](agents/outbound-org-maps/n8n/README.md) |
| [Meeting notes to CRM updates](agents/meeting-to-crm/) | What changed on each deal after the customer call, and which deals have gone quiet? | Reads meeting notes, proposes deal updates with a supporting quote, applies low-risk fields itself, asks the deal owner to approve forecast fields and flags quiet deals. | [Approval cards](agents/meeting-to-crm/out/approval_cards.md) |

### All 24 builds

- **Planning and pay.** [Annual sales plan](workflows/annual-sales-plan/), [Commission calculator](workflows/commission-calculator/), [Forecast and pipeline](workflows/forecast-and-pipeline/), [Funnel reporting pack](workflows/funnel-reporting/), [Segment coverage](workflows/segment-coverage/)
- **Leads and pipeline.** [AI account scoring](agents/ai-account-scoring/), [Buying signal routing](workflows/buying-signal-routing/), [Deal assistant tool layer](agents/deal-assistant-mcp/), [Inbound lead qualification](agents/inbound-lead-qualification/), [Meeting notes to CRM updates](agents/meeting-to-crm/), [Outbound org maps](agents/outbound-org-maps/), [Webinar follow-up](workflows/webinar-follow-up/)
- **Quote to cash.** [Contract redline review](agents/contract-redline-review/), [Deal to invoice](workflows/deal-to-invoice/), [Order to fulfilment](workflows/order-to-fulfilment/), [Quote approval routing](workflows/quote-approval-routing/), [Weekly cash forecast](workflows/weekly-cash-forecast/)
- **Customers and partners.** [Customer health and solution priority](workflows/customer-health-and-solution-priority/), [Knowledge assistant](agents/knowledge-assistant/), [Partner compliance audit](agents/partner-compliance-audit/)
- **Systems and governance.** [Agent controls kit](agentkit/), [AI agent registry and gate](agents/agent-registry/), [CRM data quality monitor](workflows/crm-data-quality-monitor/), [GTM stack audit](workflows/gtm-stack-audit/)

<!-- catalogue:end -->

Each build page opens with the real work behind it, then what the build does for a revenue team, the workflow on one page, what it found and its limits. What each run found is also in the [build catalogue](docs/CATALOGUE.md), and where each build sits in the life of a customer is on [the map](docs/MAP.md).

## How I work

- **Design before build.** Every build starts from a one-page design: the problem, the rules and their reasons, and what "working" means.
- **Checked against a known answer.** Behaviours are planted in the shared data on purpose, and each build is scored against that list. Then my red-team pass attacks it: a check removed to see whether a test notices, bad input fed in, every number on its page traced back to a file. What broke is written up.
- **AI agents never write on their own.** Seven of the eight agents share one [controls library](agentkit/): untrusted text is fenced, extracted facts must quote their source, writes wait in an approval queue, and every action is logged. A [registry](agents/agent-registry/) checks all eight and fails CI when one breaks the written policy.
- **Every page says what it does not show.** Limits sit next to the results, and the decisions a real team would have to make are named.

More on the method: [How this is made](docs/HOW-IT-IS-MADE.md).

## What this is and is not

Nethbrook is an invented company and all data is synthetic, so the results here are not real-world results; the real ones are in the "From my work" line on each page. Thresholds and policies are defaults a real team would set for itself. The AI agents are scored on a rules baseline: their model step is wired with call and cost caps and has not had a live run. Two builds have touched a real system: the quote approval fields ran in a HubSpot developer test account, and the target-account play runs in n8n on pinned sample data.

## Run it

Python 3.12 or later. `make install`, then `make test` for every test set or `make run` to rebuild every output. One build on its own: `python workflows/commission-calculator/run.py`. The [running guide](docs/RUNNING.md) has a five-minute start.
