# GTM Workflows

[![tests](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml/badge.svg?branch=integration)](https://github.com/artemijklymenko/gtm-workflows/actions/workflows/tests.yml)

Worked examples of revenue operations problems on one fictional company, Nethbrook. Each example has a design page written before the code, tests, an independent review and an honest list of what broke.

This repo is not real company data. It is not connected to a CRM. It claims no real-world results.

Draft for review. The open decisions in each build are not yet confirmed by the owner.

## The builds

| Build | Question it answers | Found on the synthetic data | Status |
| --- | --- | --- | --- |
| [quote-approval-routing](quote-approval-routing/) | Who must approve a sales quote, and why? | The written policy turns into one tested decision. The engine and a second implementation (the oracle) agree on all 65,772 generated quotes. | 199 tests passing. Live CRM: none. Live AI model: none. |
| [forecast-and-pipeline](forecast-and-pipeline/) | What should the quarter forecast say, and which Commit deals need a look? | The call is the reps' own Commit plus a challenge figure, because no weighted method clearly beats raw Commit on three finished quarters. The flags rank loss risk. They do not separate deals that will slip from deals that will not. | 104 tests passing. Live CRM: none. Live AI model: none. |
| [customer-health-and-solution-priority](customer-health-and-solution-priority/) | Which customers are at risk, and which requested solutions should be built, sold or declined? | Red flagged 15 of 15 churn or downgrade events one month ahead, on a backtest that is easier than real life. The combined score is only marginally ahead of a simpler usage-based score. | 101 tests passing. Live CRM: none. Live AI model: none. |
| [segment-coverage](segment-coverage/) | Which segments earn their rep coverage, and who should cover what? | The model recommends no rep move and no segment cut. One segment is a lead just under the evidence bar, and one judgment call is left for a person. | 154 tests passing. Live CRM: none. Live AI model: none. |
| [ai-account-scoring](ai-account-scoring/) | Can rules and a model produce a checked pre-meeting brief with a person approving it? | The fit score is not validated and runs in shadow mode. The later-deal test was inconclusive, with the point estimate unfavourable. | 127 tests passing. Live CRM: none. Live AI model: none, briefs come from an offline stand-in. |

The shared data has its own tests: 48 passing. All six test sets total 733 tests.

## One company, one data set

`company/` describes Nethbrook, a fictional B2B SaaS business. `data/` holds 13 tables about it (reps, segments, products, accounts, deals, deal history, weekly snapshots, customers, monthly health inputs, solutions, solution requests, quotes and quote lines). One command generates them: `python data/generate.py`. The output is deterministic, so two runs give identical files.

Behaviours were planted in the data on purpose. They are listed in `data/PLANTED_PATTERNS.md`. Each data build is compared against that list in its `VALIDATION.md`. The honest limit is this: the builds were written without consulting that file, but that cannot be proven from the git history, because the file was in the repository throughout. Each build's change log says what changed after the file was read. The quote approval build does not use the data.

## How each build is put together

Every build folder has the same parts.

- `DESIGN.md`, written first. Later changes are dated amendments.
- A config file (`config.yaml`, or `policy/approval_policy.yaml` for quote approvals) that holds the rules and thresholds.
- Code, and tests that run against it.
- Generated reports, rebuilt by one command.
- `VALIDATION.md`, which compares the result with the planted patterns (the four builds that use the data).
- `CHANGELOG.md`, which lists every change in order with before and after numbers.
- A "What breaks, and how it was found" section in the README.

## How this was built

Built with an AI coding assistant. A separate reviewer that had not seen the build being made then reviewed each build. The fixes are in each change log. The owner's part is the problem definition, the design decisions and the review. The open decisions listed in each `DESIGN.md` are the owner's to confirm.

## Where to start

- For a one-page view of any build, read its README. Each one opens with the problem and states its limits near the top.
- For the reasoning, read its `DESIGN.md`. For what went wrong, read the "What breaks" section and the `CHANGELOG.md`.
- For a negative result written up in full, read `ai-account-scoring/VALIDATION.md`.
- For the data and what was hidden in it, read `data/README.md` and `data/PLANTED_PATTERNS.md`.

## What the repo does not show

- No build has run against a real CRM. The HubSpot build for quote approvals generated field definitions and checked them in a simulator, and the live build has not been run.
- No live AI model has been run. The brief writer uses an offline stand-in, so brief quality is unknown.
- All findings are about synthetic data. Samples are small, and the planted behaviours are cleaner than real ones.
- Some builds set thresholds after the planted-pattern list was read. Each build marks where.

## Run everything

Python 3.12 or later. One install line, from the repo root:

```
pip install "pyyaml>=6.0" "pytest>=8.0" "matplotlib>=3.8" "requests>=2.31"
```

Tests and report regeneration for each build, from the repo root:

```
# data (13 tables, deterministic)
python -m pytest data/tests -q
python data/generate.py

# quote approvals (run inside its folder)
cd quote-approval-routing
python -m pytest -q
python scripts/exhaustive_check.py
python hubspot/render_formulas.py --check
cd ..

# forecast and pipeline
python -m pytest forecast-and-pipeline -q
python forecast-and-pipeline/run.py

# customer health and solution priority
python -m pytest customer-health-and-solution-priority -q
python customer-health-and-solution-priority/run.py

# segment coverage (run.py about 75 s, validate.py about 45 s)
python -m pytest segment-coverage/tests -q
python segment-coverage/run.py
python segment-coverage/validate.py

# AI account scoring
python -m pytest ai-account-scoring -q
python ai-account-scoring/run_demo.py
```

A full run leaves the working tree unchanged, because the generated reports regenerate identically. Each build has its own `requirements.txt`. The GitHub Actions workflow runs one job per build on Python 3.12.
