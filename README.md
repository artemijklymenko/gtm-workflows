# GTM Workflows

[![tests](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml/badge.svg?branch=integration)](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml)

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

## The map

Where each build sits in the life of a customer, from the plan to the renewal.

```mermaid
flowchart LR
    subgraph PLAN["Plan the year"]
        direction TB
        p1["Annual sales plan"]
        p2["Segment coverage"]
        p3["Commission calculator"]
    end
    subgraph FIND["Find and qualify"]
        direction TB
        f1["Inbound lead qualification"]
        f2["Outbound org maps"]
        f3["Buying signal routing"]
        f4["Webinar follow-up"]
        f5["AI account scoring"]
    end
    subgraph SELL["Run the pipeline"]
        direction TB
        s1["Meeting notes to CRM updates"]
        s2["Deal assistant tool layer"]
        s3["Forecast and pipeline"]
        s4["Funnel reporting pack"]
    end
    subgraph CLOSE["Quote and contract"]
        direction TB
        c1["Quote approval routing"]
        c2["Contract redline review"]
    end
    subgraph CASH["Bill and collect"]
        direction TB
        b1["Deal to invoice"]
        b2["Order to fulfilment"]
        b3["Weekly cash forecast"]
    end
    subgraph KEEP["Keep and grow"]
        direction TB
        k1["Customer health and solution priority"]
        k2["Knowledge assistant"]
        k3["Partner compliance audit"]
    end
    subgraph BASE["Underneath all of it"]
        direction LR
        g1["CRM data quality monitor"]
        g2["GTM stack audit"]
        g3["Agent controls kit"]
        g4["AI agent registry and gate"]
    end
    PLAN --> FIND --> SELL --> CLOSE --> CASH --> KEEP
    BASE -.-> SELL
```

## Start here

| If the interest is | Open | What it shows |
| --- | --- | --- |
| Money moving correctly | [Deal to invoice](workflows/deal-to-invoice/), [Commission calculator](workflows/commission-calculator/) | What happens when a link to finance breaks, and pay a rep can check line by line |
| AI agents that can be trusted with a CRM | [Meeting notes to CRM updates](agents/meeting-to-crm/), [Agent controls kit](agentkit/), [Agent registry](agents/agent-registry/) | Which fields an agent may change alone, which need a person, and how that is enforced and tested |
| Planning with sales leadership | [Annual sales plan](workflows/annual-sales-plan/), [Funnel reporting pack](workflows/funnel-reporting/) | Target, capacity, quotas and territories that agree with each other, and one definition per metric |
| Keeping the systems honest | [CRM data quality monitor](workflows/crm-data-quality-monitor/), [GTM stack audit](workflows/gtm-stack-audit/) | A standing data control, and a tool consolidation plan dated to each renewal |

## The builds

<!-- catalogue:start -->

### Planning and pay

| Build | Type | The question it answers | What it does |
| --- | --- | --- | --- |
| [Annual sales plan](workflows/annual-sales-plan/) | Workflow | What is next year's bookings target, how many reps does it take and by when, what quota does each carry, and which accounts does each own? | Builds one FY2027 plan from the shared data: target, month by month capacity, hiring plan, territory rebalance and quotas, with scenarios and a sensitivity table. |
| [Commission calculator](workflows/commission-calculator/) | Workflow | What is each rep owed this month, and can they check it themselves? | Turns a written compensation plan into config, calculates monthly statements from closed deals, locks closed months, and gives finance payroll and accrual files that agree to the cent. |
| [Forecast and pipeline](workflows/forecast-and-pipeline/) | Workflow | What should the quarter forecast say, and which deals need review? | Backtests weighted forecast methods against the reps' own Commit call, and flags open deals that need a manager's review. |
| [Funnel reporting pack](workflows/funnel-reporting/) | Workflow | Which funnel numbers can sales and finance both sign, and which changes are real? | A weekly funnel pack built on a metric dictionary where every metric has one definition in code, immature cohorts are held back, and small samples cannot raise false alarms. |
| [Segment coverage](workflows/segment-coverage/) | Workflow | Which segments earn their rep coverage, and who should cover what? | Tests whether each segment's win rate justifies its rep coverage, with a shuffle test setting the evidence bar before any move is proposed. |

### Leads and pipeline

| Build | Type | The question it answers | What it does |
| --- | --- | --- | --- |
| [AI account scoring](agents/ai-account-scoring/) | AI agent | Can rules and a model write a checked pre-meeting brief? | Scores account fit with a rubric, drafts a pre-meeting brief with a model step, and holds every brief for human approval behind logged checks. |
| [Buying signal routing](workflows/buying-signal-routing/) | Workflow | Which buying signals deserve a rep's time, and who gets the alert? | Filters, scores and routes buying signals to the right rep, and backtests each rule against what was planted in the data. |
| [Deal assistant tool layer](agents/deal-assistant-mcp/) | AI agent | Can a rep or manager ask pipeline questions in chat and get answers from the CRM, with writes held for approval? | An MCP server over the CRM data with row-level permissions, an approval gate on writes, an audit log and a 60-question eval set. |
| [Inbound lead qualification](agents/inbound-lead-qualification/) | AI agent | Can every inbound lead be qualified, routed and answered inside the response target without a person reading it first? | Reads each form lead, matches it to the CRM, routes it by a written decision table and drafts a first reply that a rep approves. |
| [Meeting notes to CRM updates](agents/meeting-to-crm/) | AI agent | What changed on each deal after the customer call, and which deals have gone quiet? | Reads meeting notes, proposes deal updates with a supporting quote, applies low-risk fields itself, asks the deal owner to approve forecast fields and flags quiet deals. |
| [Outbound org maps](agents/outbound-org-maps/) | AI agent | Who is on the buying committee at each target account, who is missing, and who should be contacted first? | Maps the buying committee of each target account from a messy contact list, lists the gaps, plans the first three contacts with reasons and drafts openers that wait for approval. |
| [Webinar follow-up](workflows/webinar-follow-up/) | Workflow | Who should follow up with each webinar registrant, how fast, and did it matter? | Matches webinar registrants to accounts, classifies and scores them, and queues the right follow-up for the right person on the day of the event. |

### Quote to cash

| Build | Type | The question it answers | What it does |
| --- | --- | --- | --- |
| [Contract redline review](agents/contract-redline-review/) | AI agent | Which of a customer's contract changes are routine, which have a pre-approved fallback, and which must go to Legal, Finance or Security? | Reads a returned customer contract against the standard template and a written playbook, then gives the deal owner a one-page review that routes each change. |
| [Deal to invoice](workflows/deal-to-invoice/) | Workflow | What happens when the link between a closed deal and finance breaks? | Sends closed deals to finance only when the billing details are ready, queues fixes for the rest, and reconciles what finance received. |
| [Order to fulfilment](workflows/order-to-fulfilment/) | Workflow | Can paid shop orders reach the print vendor and ship with a person involved only when an order is wrong? | Takes paid shop orders for badge kits and terminals to the print vendor and on to shipped, and sends only broken orders to an exceptions queue with a fix. |
| [Quote approval routing](workflows/quote-approval-routing/) | Workflow | Who must approve a sales quote, and why? | Turns the written discount and credit approval policy into one tested decision that names the approver and the reason, with matching CRM formulas. |
| [Weekly cash forecast](workflows/weekly-cash-forecast/) | Workflow | How much cash will arrive over the next 13 weeks, what changed since last week, and who needs chasing? | Builds a 13-week collections forecast from contracts and each customer's own payment history, backtests it every Monday, and ranks whom to chase. |

### Customers and partners

| Build | Type | The question it answers | What it does |
| --- | --- | --- | --- |
| [Customer health and solution priority](workflows/customer-health-and-solution-priority/) | Workflow | Which customers are at risk, and which requested solutions get built? | Scores customer health from usage, tickets, late invoices, executive contact and survey answers, then ranks the solutions customers asked for. |
| [Knowledge assistant](agents/knowledge-assistant/) | AI agent | Can staff get product answers that show their source, and can sales hear each week what shipped and who it matters to? | Answers product questions only from current documents with a source for every sentence, logs what they cannot answer, and drafts a weekly sales note for an editor to approve. |
| [Partner compliance audit](agents/partner-compliance-audit/) | AI agent | Is each partner application complete before Legal sees it, and what changed on each partner's pages that breaks a rule this month? | Checks partner applications against the onboarding requirements and audits only what changed on partner pages each month, with a person approving every message sent. |

### Systems and governance

| Build | Type | The question it answers | What it does |
| --- | --- | --- | --- |
| [Agent controls kit](agentkit/) | Shared library | What stops an AI agent from writing to the CRM without a person, a log and a test behind it? | Shared controls for every agent build: one model contract, a guard for untrusted text, an approval queue, a hash-chained audit log, an eval harness and a manifest. |
| [AI agent registry and gate](agents/agent-registry/) | Workflow | Which AI agents exist, what may each one touch, and has each one earned its status? | Reads every agent manifest and the evidence each agent left, then generates a registry, permissions matrix, promotion conditions and run statistics, and fails CI when an agent breaks policy. |
| [CRM data quality monitor](workflows/crm-data-quality-monitor/) | Workflow | Which CRM records are wrong today, who fixes each one, and is the data getting better or worse? | Scans the CRM daily against 27 rules, applies safe fixes, writes merge plans for approval and sends each owner a ranked digest, with a quality score over time. |
| [GTM stack audit](workflows/gtm-stack-audit/) | Workflow | What do the revenue tools cost, who uses them, and what can be cut before each renewal? | Audits an invented 22-tool revenue stack for cost, seat use, overlap and renewal dates, then writes a consolidation plan and a renewal calendar with savings dated at renewal. |

<!-- catalogue:end -->

What each run found, with the numbers, is in the [build catalogue](docs/CATALOGUE.md). Terms are explained in the [glossary](docs/GLOSSARY.md).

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

The method is written up in [CONTRIBUTING.md](CONTRIBUTING.md), and the way the repo fits together in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The review in step 3 is a second, independent agent session, not a person.

## What this is and is not

- The data is synthetic and the company, Nethbrook, is invented. Names are generated, and any match with a real person or company is a coincidence. The company brief is in [company/](company/README.md).
- Nothing here is a real-world result. Samples are small and the planted behaviours are cleaner than real ones.
- There is no production system behind it. One build ran its calculated fields in a HubSpot developer test account with test records.
- Thresholds and policies are defaults for an invented company. Each build lists the decisions a real team would have to make.
- Behaviours were planted in the shared data and listed in `data/PLANTED_PATTERNS.md`. Each build's `VALIDATION.md` compares its result with what was planted and marks any threshold set after that list was read.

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
docs/         catalogue, architecture, running guide, glossary
tools/        catalogue generator, CI matrix, repo checks
```
