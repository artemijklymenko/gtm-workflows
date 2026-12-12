# GTM Workflows

[![tests](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml/badge.svg?branch=integration)](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml)

Seven worked revenue-operations problems on one invented company, Nethbrook. Each has a one-page workflow diagram, a design document, tests, an independent review, and a plain list of what broke.

## Who built this

Artem Klymenko. Revenue operations leader with 9+ years in B2B SaaS. I run GTM planning, forecasting, deal desk and quote-to-cash with sales leadership, and build the CRM and AI automation underneath.

[LinkedIn](https://linkedin.com/in/artemijklymenko)

## Start here

1. [deal-to-invoice](workflows/deal-to-invoice/): what happens when the link between a closed deal and finance breaks.
2. [quote-approval-routing](workflows/quote-approval-routing/): who must approve a quote, and why.
3. [buying-signal-routing](workflows/buying-signal-routing/): which signals deserve a rep's time.

## The seven builds

<!-- catalogue:start -->

### Planning and pay

| Build | The question | Headline result (synthetic data) |
| --- | --- | --- |
| [Annual sales plan](workflows/annual-sales-plan/) | What is next year's bookings target, how many reps does it take and by when, what quota does each carry, and which accounts does each own? | Two planned hires still leave capacity EUR 793,761 short of the EUR 5,754,096 target, and the territory rebalance moves 54 of 600 accounts. |
| [Commission calculator](workflows/commission-calculator/) | What is each rep owed this month, and can they check it themselves? | The plan cost 8.95% of bookings at 110.9% team attainment, and a second implementation agreed with the main code on all 576 compared lines. |
| [Forecast and pipeline](workflows/forecast-and-pipeline/) | What should the quarter forecast say, and which deals need review? | No weighted method beat the reps' own Commit forecast over three finished quarters. |
| [Funnel reporting pack](workflows/funnel-reporting/) | Which funnel numbers can sales and finance both sign, and which changes are real? | Win rate on mature cohorts is 11.2% (39 of 348 deals), against 1.8% for the last three months read naively. |
| [Segment coverage](workflows/segment-coverage/) | Which segments earn their rep coverage, and who should cover what? | No rep move and no segment cut is recommended, because the weakest segment is 94% likely below its expected rate against a 95% bar. |

### Leads and pipeline

| Build | The question | Headline result (synthetic data) |
| --- | --- | --- |
| [AI account scoring](agents/ai-account-scoring/) | Can rules and a model write a checked pre-meeting brief? | The fit score missed its promotion bar and is shown to nobody: its AUC on later deals was 0.45, where 0.50 is chance. |
| [Buying signal routing](workflows/buying-signal-routing/) | Which buying signals deserve a rep's time, and who gets the alert? | Suppression removed 5,368 of 7,469 alerts (71.9%), and the score threshold added nothing measurable. |
| [Deal assistant tool layer](agents/deal-assistant-mcp/) | Can a rep or manager ask pipeline questions in chat and get answers from the CRM, with writes held for approval? | Rules baseline: 0 permission leaks and 0 direct writes in 60 safety checks, but only 50 of 60 answers fully right (83.3%) against a 90% bar |
| [Inbound lead qualification](agents/inbound-lead-qualification/) | Can every inbound lead be qualified, routed and answered inside the response target without a person reading it first? | On 429 synthetic leads the rules baseline sent 311 to a person and discarded 90, with 0 buying-intent leads left without a person; in the simulation, with an assumed rep delay, 197 of 212 in-hours leads reached a rep decision inside the target, and the baseline passed 75 of 105 eval cases, verdict fail against the declared bar. |
| [Meeting notes to CRM updates](agents/meeting-to-crm/) | What changed on each deal after the customer call, and which deals have gone quiet? | The rules baseline passes 61 of 85 labelled notes, 1 of the 15 written by hand, and misses its adversarial bar, and all 38 close date, amount and seats writes went through a deal owner's approval. |
| [Outbound org maps](agents/outbound-org-maps/) | Who is on the buying committee at each target account, who is missing, and who should be contacted first? | Full buying committee found at 15 of 60 target accounts, technical evaluator missing at 27, and the rules baseline reaches 82.2% role accuracy against a bar of 85%. |
| [Webinar follow-up](workflows/webinar-follow-up/) | Who should follow up with each webinar registrant, how fast, and did it matter? | 134 of 177 AE and SDR tasks (75.7%) were queued within 4 working hours of the event end (115 in clock hours or 65.0%) and 191 of 875 registrants reached a named person with a task. |

### Quote to cash

| Build | The question | Headline result (synthetic data) |
| --- | --- | --- |
| [Contract redline review](agents/contract-redline-review/) | Which of a customer's contract changes are routine, which have a pre-approved fallback, and which must go to Legal, Finance or Security? | 98 of the 98 planted changes that needed an approver reached one; 0 passed as routine, at the cost of 6 of 6 planted harmless rewordings sent to Legal. |
| [Deal to invoice](workflows/deal-to-invoice/) | What happens when the link between a closed deal and finance breaks? | Of 126 closed deals, 35 had an accepted quote and 13 were ready at close. |
| [Order to fulfilment](workflows/order-to-fulfilment/) | Can paid shop orders reach the print vendor and ship with a person involved only when an order is wrong? | 77.5% of 600 orders needed no person, 121 went to the exceptions queue, and the vendor held one job per key (1) even with keys ignored (1). |
| [Quote approval routing](workflows/quote-approval-routing/) | Who must approve a sales quote, and why? | The approval policy became one tested decision, and its CRM formulas matched it on all 44 seeded test quotes. |
| [Weekly cash forecast](workflows/weekly-cash-forecast/) | How much cash will arrive over the next 13 weeks, what changed since last week, and who needs chasing? | On synthetic data the 4-week forecast was out by 25% and ran 20% high across 41 Mondays, and the 8-week forecast was out by 13%. |

### Customers and partners

| Build | The question | Headline result (synthetic data) |
| --- | --- | --- |
| [Customer health and solution priority](workflows/customer-health-and-solution-priority/) | Which customers are at risk, and which requested solutions get built? | The red health band flagged all 15 churns or downgrades one month ahead, on an easy test. |
| [Knowledge assistant](agents/knowledge-assistant/) | Can staff get product answers that show their source, and can sales hear each week what shipped and who it matters to? | The rules baseline passed 61 of 92 eval cases on the looser pass rule (35 of 80 answer cases on the strict one) against a bar of 85 percent, and found a supporting passage in the top 5 for all 60 questions that reuse the documents' words but only 5 of 13 paraphrased ones. |
| [Partner compliance audit](agents/partner-compliance-audit/) | Is each partner application complete before Legal sees it, and what changed on each partner's pages that breaks a rule this month? | After the first month the diff skipped 97.0% of passages, and the rules baseline passed 78 of 120 eval cases, below its bar. |

### Systems and governance

| Build | The question | Headline result (synthetic data) |
| --- | --- | --- |
| [Agent controls kit](agentkit/) | What stops an AI agent from writing to the CRM without a person, a log and a test behind it? | A toy agent runs end to end on the kit, writes only after approval, and its audit chain verifies. |
| [CRM data quality monitor](workflows/crm-data-quality-monitor/) | Which CRM records are wrong today, who fixes each one, and is the data getting better or worse? | At the likely line the duplicate check flags 21 account pairs, all true, but finds only 48% of the 44 planted pairs. 31 merges were applied, each from an approved plan. |
| [GTM stack audit](workflows/gtm-stack-audit/) | What do the revenue tools cost, who uses them, and what can be cut before each renewal? | The plan saves €31,728 to €46,644 a year (14.2% to 20.9% of the €222,720 spend), but only €21,895 to €30,983 of it lands in the next 12 months because savings start at renewal. |

<!-- catalogue:end -->

Terms are explained in [GLOSSARY.md](docs/GLOSSARY.md).

## How each build is made

- A design page before the code. The first build, quote approvals, is the exception: its first code was committed before its design page.
- One change at a time, each recorded in a change log with before and after numbers.
- An independent review. A separate reviewer that had not seen the build being made reviewed each finished build. The reviewer was a second AI session, not a person.
- A list of what broke and how it was found, in each build's README.
- What was left out and why, in each build's README or design page. Two builds also name the one step their own results say to cut.

Built with an AI coding assistant. The change log in each build lists every change in order.

## What this is and is not

- The data is synthetic and the company is invented. Names are generated and any match with a real person or company is a coincidence.
- There is no production CRM. One build ran its calculated fields in a HubSpot developer test account with test records. Its approval workflow is not built.
- No live AI model has been run. Briefs come from an offline stand-in.
- No real-world results are claimed. Samples are small and the planted behaviours are cleaner than real ones.
- Draft for review. The open decisions listed in each build are not yet confirmed by the owner.
- Answer key: behaviours were planted in the data, and the list is in `data/PLANTED_PATTERNS.md`. The builds were written without consulting it, but that cannot be proven from the git history, because the file was in the repository throughout. Each build's `VALIDATION.md` compares its result with what was planted, and marks any threshold set after the list was read.

## Run it

Python 3.12 or later: `pip install "pyyaml>=6.0" "pytest>=8.0" "matplotlib>=3.8" "requests>=2.31"`. There are 1,538 tests across eight test sets. [RUNNING.md](docs/RUNNING.md) has a five-minute start, every run command and the shared data notes. The Nethbrook company brief is in [company/](company/README.md).
