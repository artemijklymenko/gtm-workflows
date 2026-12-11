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

| Build | The question | What it found (synthetic data) |
| --- | --- | --- |
| [quote-approval-routing](workflows/quote-approval-routing/) | Who must approve a sales quote, and why? | The written policy became one tested decision. Its HubSpot formulas matched it on all 44 test quotes; 4 credit cases could not be tested there, and the approval workflow is not built. |
| [forecast-and-pipeline](workflows/forecast-and-pipeline/) | What should the quarter forecast say, and which deals need review? | No weighted method clearly beat the reps' own Commit on three finished quarters. The flags rank loss risk on a small sample and do not predict slips. |
| [customer-health-and-solution-priority](workflows/customer-health-and-solution-priority/) | Which customers are at risk, and which requested solutions get built? | Red flagged all 15 churns or downgrades a month ahead, on an easy test. A simpler usage-and-trend score matched it at one month, did better at two and caught fewer at three (6 against 9 of 13). |
| [segment-coverage](workflows/segment-coverage/) | Which segments earn their rep coverage, and who should cover what? | The model recommends no rep move and no segment cut. One segment is just under the evidence bar. |
| [ai-account-scoring](agents/ai-account-scoring/) | Can rules and a model write a checked pre-meeting brief? | The fit score did not meet its bar, so it is computed and logged but shown to nobody. The later-deal test was inconclusive, with the best estimate unfavourable. |
| [deal-to-invoice](workflows/deal-to-invoice/) | What happens when the link between a closed deal and finance breaks? | Of 126 closed deals, 35 had a quote in the data and 13 passed the readiness gate. Duplicate protection depends on finance honoring keys, and a wrong invoice builder still passes reconciliation. |
| [buying-signal-routing](workflows/buying-signal-routing/) | Which buying signals deserve a rep's time, and who gets the alert? | Suppression removes most of the volume. The score threshold adds nothing measurable, on data built so that only signal type matters. |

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
