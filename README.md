# GTM Workflows

[![tests](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml)

Revenue operations work that can be read and run. Automations, planning models and AI agents for a go-to-market team, all built on one invented B2B software company. Each one has a one-page workflow, a design page, tests, a review by a reviewer that did not build it, and one command that reruns it.

## Who built this

Artem Klymenko. Revenue operations leader with 9+ years in B2B SaaS. I run GTM planning, forecasting, deal desk and quote-to-cash with sales leadership, and build the CRM and AI automation underneath.

[LinkedIn](https://linkedin.com/in/artemijklymenko)

## Who did what

AI coding agents wrote the code, the tests and the first draft of every page, and a second agent session reviewed each build. That is how I work. This repository shows what it takes to do that with controls.

My part:

- **The problems.** Every build comes from work I have done in revenue and business operations: deal desk and quote approvals, quote to cash and the link to finance, forecasting and pipeline reviews, planning and quotas, lead qualification and routing, customer health, and AI automation with approval boundaries.
- **The ground rules.** Think before building, with the design on a page. Invented data only, nothing from an employer or a customer. Every page says what the build shows and what it does not.
- **The bar.** A build is listed once it has a design page, tests and a review by a session that did not build it.
- **What goes on `main`.** I decide what is listed here.

The thresholds and policies inside the builds are defaults for an invented company, not decisions made for a real team. Each page lists them under "Decisions a team would need to make".

## Start here

Five builds to open first. They cover the deal desk, the forecast, the link to finance and two AI agents that work on the CRM.

<!-- catalogue:start -->

| Build | Type | The question it answers | What it does |
| --- | --- | --- | --- |
| [Quote approval routing](workflows/quote-approval-routing/) | Workflow | Who must approve a sales quote, and why? | Turns the written discount and credit approval policy into one tested decision that names the approver and the reason, with matching CRM formulas. |
| [Forecast and pipeline](workflows/forecast-and-pipeline/) | Workflow | What should the quarter forecast say, and which deals need review? | Backtests weighted forecast methods against the reps' own Commit call, and flags open deals that need a manager's review. |
| [Deal to invoice](workflows/deal-to-invoice/) | Workflow | What happens when the link between a closed deal and finance breaks? | Sends closed deals to finance only when the billing details are ready, queues fixes for the rest, and reconciles what finance received. |
| [Inbound lead qualification](agents/inbound-lead-qualification/) | AI agent | Can every inbound lead be qualified, routed and answered inside the response target without a person reading it first? | Reads each form lead, matches it to the CRM, routes it by a written decision table and drafts a first reply that a rep approves. |
| [Meeting notes to CRM updates](agents/meeting-to-crm/) | AI agent | What changed on each deal after the customer call, and which deals have gone quiet? | Reads meeting notes, proposes deal updates with a supporting quote, applies low-risk fields itself, asks the deal owner to approve forecast fields and flags quiet deals. |

### All 25 builds

- **Planning and pay.** [Annual sales plan](workflows/annual-sales-plan/), [Commission calculator](workflows/commission-calculator/), [Forecast and pipeline](workflows/forecast-and-pipeline/), [Funnel reporting pack](workflows/funnel-reporting/), [Segment coverage](workflows/segment-coverage/)
- **Leads and pipeline.** [AI account scoring](agents/ai-account-scoring/), [Buying signal routing](workflows/buying-signal-routing/), [Deal assistant tool layer](agents/deal-assistant-mcp/), [Inbound lead qualification](agents/inbound-lead-qualification/), [Meeting notes to CRM updates](agents/meeting-to-crm/), [Outbound org maps](agents/outbound-org-maps/), [Target-account signal play (n8n)](workflows/target-account-signal-play/), [Webinar follow-up](workflows/webinar-follow-up/)
- **Quote to cash.** [Contract redline review](agents/contract-redline-review/), [Deal to invoice](workflows/deal-to-invoice/), [Order to fulfilment](workflows/order-to-fulfilment/), [Quote approval routing](workflows/quote-approval-routing/), [Weekly cash forecast](workflows/weekly-cash-forecast/)
- **Customers and partners.** [Customer health and solution priority](workflows/customer-health-and-solution-priority/), [Knowledge assistant](agents/knowledge-assistant/), [Partner compliance audit](agents/partner-compliance-audit/)
- **Systems and governance.** [Agent controls kit](agentkit/), [AI agent registry and gate](agents/agent-registry/), [CRM data quality monitor](workflows/crm-data-quality-monitor/), [GTM stack audit](workflows/gtm-stack-audit/)

<!-- catalogue:end -->

What each run found, with the numbers, is in the [build catalogue](docs/CATALOGUE.md). Where each build sits in the life of a customer, from the plan to the renewal, is on [the map](docs/MAP.md). Terms are explained in the [glossary](docs/GLOSSARY.md).

## How the AI agents are controlled

Every agent is ordinary, tested code with a few marked steps where a language model makes a judgement. The model never writes to a system on its own.

- **One set of controls.** All agents use the [agent controls kit](agentkit/): untrusted text is cleaned and fenced, extracted facts must quote their source, writes go through an approval queue, and every action lands in a tamper-evident log.
- **Evals before trust.** Each agent has a labelled eval set and a pass bar written down before anything was scored. A rules baseline is scored on it and reported, including where it fails. That failure is the case for using a model on that step.
- **Live model runs are wired and switched off.** Each agent can run its eval set through a live model from a manual workflow. None has been run yet, so the pages report baseline scores only and say so.
- **One registry.** The [agent registry](agents/agent-registry/) lists every agent, what it may read and write, who approves, and whether it has earned its status. CI fails an agent that breaks the policy.

## How each build is made

1. A design page before the code: the problem, the workflow on one page, the rules and their reasons, and what "working" means.
2. Small changes, each with a line in the build's change log.
3. An independent review. A separate reviewer that had not seen the build being made tries to break it: removes a check to see whether a test notices, feeds it bad input, traces every number on the page back to a file.
4. What the review found goes on the build's page under "What broke while building it".

The method, where the repo falls short of it, and how the pieces fit together are on one page: [How this is made](docs/HOW-IT-IS-MADE.md). The review in step 3 is a second, independent agent session, not a person.

## What this is and is not

- The data is synthetic and the company, Nethbrook, is invented. Names are generated, and any match with a real person or company is a coincidence. The company brief is in [company/](company/README.md).
- Nothing here is a real-world result. Samples are small and the planted behaviours are cleaner than real ones.
- There is no production system behind it. One build ran its calculated fields in a HubSpot developer test account with test records.
- Thresholds and policies are defaults for an invented company. Each build lists the decisions a real team would have to make.
- Behaviours were planted in the shared data and listed in `data/PLANTED_PATTERNS.md`. Each build's `notes/VALIDATION.md` compares its result with what was planted and marks any threshold set after that list was read.

## Run it

Python 3.12 or later.

```
make install     # everything needed to run offline
make test        # every test set
make run         # rebuild every build's outputs
make check       # links, wording, secrets, catalogue, lint
```

One build on its own: `python workflows/commission-calculator/run.py`. [docs/RUNNING.md](docs/RUNNING.md) has a five-minute start and every command.

## Layout

```
agentkit/     shared controls for the AI agents
agents/       one folder per AI agent
workflows/    one folder per automation or planning model
company/      the invented company
data/         shared synthetic data and its generator
docs/         catalogue, map, running guide, how this is made, glossary
tools/        catalogue generator, CI matrix, repo checks
```
