# GTM Workflows

[![tests](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml/badge.svg?branch=integration)](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml)

Seven worked revenue-operations problems on one invented company, Nethbrook, each drawn on one page before any code, tested, independently reviewed, with a plain list of what broke and what was cut.

## Who built this

Artem Klymenko. Revenue operations leader with 9+ years in B2B SaaS. I run GTM planning, forecasting, deal desk and quote-to-cash with sales leadership, and build the CRM and AI automation underneath.

[LinkedIn](https://linkedin.com/in/artemijklymenko)

## Start here

1. [deal-to-invoice](deal-to-invoice/): what happens when the link between a closed deal and finance breaks.
2. [quote-approval-routing](quote-approval-routing/): who must approve a quote, and why.
3. [buying-signal-routing](buying-signal-routing/): which signals deserve a rep's time.

## The seven builds

| Build | The question | What it found |
| --- | --- | --- |
| [quote-approval-routing](quote-approval-routing/) | Who must approve a sales quote, and why? | The written policy became one tested decision, and its HubSpot formulas matched it on all 44 test quotes. |
| [forecast-and-pipeline](forecast-and-pipeline/) | What should the quarter forecast say, and which deals need review? | No weighted method clearly beat the reps' own Commit. The flags rank loss risk but do not predict slips. |
| [customer-health-and-solution-priority](customer-health-and-solution-priority/) | Which customers are at risk, and which requested solutions get built? | Red flagged all 15 churns or downgrades a month ahead, on an easy test. A simpler score is nearly as good. |
| [segment-coverage](segment-coverage/) | Which segments earn their rep coverage, and who should cover what? | The model recommends no rep move and no segment cut. One segment narrowly misses the evidence bar. |
| [ai-account-scoring](ai-account-scoring/) | Can rules and a model write a checked pre-meeting brief? | The fit score did not meet its own bar, so it runs hidden in shadow mode. The later-deal test was inconclusive. |
| [deal-to-invoice](deal-to-invoice/) | What happens when the link between a closed deal and finance breaks? | Only 13 of 126 closed deals were ready to invoice at close, and a wrong invoice builder still passes the reconciliation check. |
| [buying-signal-routing](buying-signal-routing/) | Which buying signals deserve a rep's time, and who gets the alert? | The test recovers the planted effect and little else. Suppression does the work; the score threshold adds nothing. |

Terms are explained in [GLOSSARY.md](GLOSSARY.md).

## How each build is made

- Design page first, written before any code.
- One change at a time, each recorded in a change log with before and after numbers.
- An independent review. A separate reviewer that had not seen the build being made reviewed each finished build.
- A list of what broke and how it was found, in each build's README.
- The step that was cut, named in the build.

Built with an AI coding assistant. The change log in each build lists every change in order.

## What this is and is not

- The data is synthetic and the company is invented. Names are generated and any match with a real person or company is a coincidence.
- There is no production CRM. One build ran its calculated fields in a HubSpot developer test account with test records. Its approval workflow is not built.
- No live AI model has been run. Briefs come from an offline stand-in.
- No real-world results are claimed. Samples are small and the planted behaviours are cleaner than real ones.
- Draft for review. The open decisions listed in each build are not yet confirmed by the owner.
- Answer key: behaviours were planted in the data, and the list is in `data/PLANTED_PATTERNS.md`. The builds were written without consulting it, but that cannot be proven from the git history, because the file was in the repository throughout. Each build's `VALIDATION.md` compares its result with what was planted, and marks any threshold set after the list was read.

## Run it

Python 3.12 or later: `pip install "pyyaml>=6.0" "pytest>=8.0" "matplotlib>=3.8" "requests>=2.31"`. There are 1,531 tests across eight test sets. [RUNNING.md](RUNNING.md) has a five-minute start, every run command and the shared data notes. The Nethbrook company brief is in [company/](company/README.md).
