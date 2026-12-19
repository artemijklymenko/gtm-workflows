# GTM Workflows

[![tests](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml)

Revenue operations work that can be read and run: lead routing, forecasting, deal desk, quote to cash, planning, pay and AI agents with approval steps, all built on one invented B2B software company.

**Artem Klymenko.** Revenue operations leader with 9+ years in B2B SaaS. I run GTM planning, forecasting, deal desk and quote-to-cash with sales leadership, and build the CRM and AI automation underneath. [LinkedIn](https://linkedin.com/in/artemijklymenko)

[![A signal play built in n8n: signal in, suppression, research, draft and QA, approval, write-back](workflows/target-account-signal-play/screenshots/canvas.png)](workflows/target-account-signal-play/)

## Start here

Five builds to open first. They cover the deal desk, the forecast, the link to finance, a signal play built in n8n and an AI agent that works on the CRM.

<!-- catalogue:start -->

| Build | Type | The question it answers | What it does |
| --- | --- | --- | --- |
| [Quote approval routing](workflows/quote-approval-routing/) | Workflow | Who must approve a sales quote, and why? | Turns the written discount and credit approval policy into one tested decision that names the approver and the reason, with matching CRM formulas. |
| [Forecast and pipeline](workflows/forecast-and-pipeline/) | Workflow | What should the quarter forecast say, and which deals need review? | Backtests weighted forecast methods against the reps' own Commit call, and flags open deals that need a manager's review. |
| [Deal to invoice](workflows/deal-to-invoice/) | Workflow | What happens when the link between a closed deal and finance breaks? | Sends closed deals to finance only when the billing details are ready, queues fixes for the rest, and reconciles what finance received. |
| [Target-account signal play (n8n)](workflows/target-account-signal-play/) | Workflow | A target account shows a buying signal. Should a rep hear about it, who do they contact first, and what do they say? | An n8n workflow that takes account signals, drops the ones a rep should not see, researches the account, drafts a first message and writes to the CRM only after approval. |
| [Meeting notes to CRM updates](agents/meeting-to-crm/) | AI agent | What changed on each deal after the customer call, and which deals have gone quiet? | Reads meeting notes, proposes deal updates with a supporting quote, applies low-risk fields itself, asks the deal owner to approve forecast fields and flags quiet deals. |

### All 25 builds

- **Planning and pay.** [Annual sales plan](workflows/annual-sales-plan/), [Commission calculator](workflows/commission-calculator/), [Forecast and pipeline](workflows/forecast-and-pipeline/), [Funnel reporting pack](workflows/funnel-reporting/), [Segment coverage](workflows/segment-coverage/)
- **Leads and pipeline.** [AI account scoring](agents/ai-account-scoring/), [Buying signal routing](workflows/buying-signal-routing/), [Deal assistant tool layer](agents/deal-assistant-mcp/), [Inbound lead qualification](agents/inbound-lead-qualification/), [Meeting notes to CRM updates](agents/meeting-to-crm/), [Outbound org maps](agents/outbound-org-maps/), [Target-account signal play (n8n)](workflows/target-account-signal-play/), [Webinar follow-up](workflows/webinar-follow-up/)
- **Quote to cash.** [Contract redline review](agents/contract-redline-review/), [Deal to invoice](workflows/deal-to-invoice/), [Order to fulfilment](workflows/order-to-fulfilment/), [Quote approval routing](workflows/quote-approval-routing/), [Weekly cash forecast](workflows/weekly-cash-forecast/)
- **Customers and partners.** [Customer health and solution priority](workflows/customer-health-and-solution-priority/), [Knowledge assistant](agents/knowledge-assistant/), [Partner compliance audit](agents/partner-compliance-audit/)
- **Systems and governance.** [Agent controls kit](agentkit/), [AI agent registry and gate](agents/agent-registry/), [CRM data quality monitor](workflows/crm-data-quality-monitor/), [GTM stack audit](workflows/gtm-stack-audit/)

<!-- catalogue:end -->

Each build page is short: what it does for a revenue team, the workflow on one page, what it found, its limits and where it would live in a real stack. What each run found is also in the [build catalogue](docs/CATALOGUE.md), and where each build sits in the life of a customer is on [the map](docs/MAP.md).

## How the work is done

AI coding agents wrote the code, the tests and the first draft of every page. That is how I work, and this repository shows what it takes to do that with controls.

- **My part.** The problems, which come from work I have done in deal desk, quote to cash, forecasting, planning, lead routing and AI automation. The ground rules: design on a page first, invented data only, and every page says what the build does not show. And what gets listed here.
- **Design first, then a review.** Each build starts from a design page. A separate reviewer that had not seen the build being made then tries to break it, and what it found is written up. That reviewer is a second agent session, not a person.
- **AI agents never write on their own.** Every agent uses the same [controls](agentkit/): untrusted text is fenced, extracted facts must quote their source, writes wait in an approval queue, and every action is logged. A [registry](agents/agent-registry/) fails CI when an agent breaks the written policy.
- **No agent has had a live model run yet.** Each is scored on a labelled set with a rules baseline, and the pages report those scores and say so.

More on the method and where the repo falls short of it: [How this is made](docs/HOW-IT-IS-MADE.md).

## What this is and is not

- The company, Nethbrook, is invented and the data is synthetic. Any match with a real person or company is a coincidence.
- Nothing here is a real-world result. Samples are small, and the behaviours planted in the data are cleaner than real ones.
- There is no production system behind it. One build ran its calculated fields in a HubSpot developer test account, and one is an n8n workflow that has run only on pinned sample data.
- Thresholds and policies are defaults for an invented company. Each build names the decisions a real team would have to make.

## Run it

Python 3.12 or later. `make install`, then `make test` for every test set or `make run` to rebuild every output. One build on its own: `python workflows/commission-calculator/run.py`. The [running guide](docs/RUNNING.md) has a five-minute start.
