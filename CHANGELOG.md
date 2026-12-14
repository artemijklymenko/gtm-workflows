# Change log

Changes to the repository as a whole, newest first. Each build keeps its own `CHANGELOG.md` with one entry per change and the before and after numbers. Dates are the day the work was committed.

## 2026-12-14

- `CONTRIBUTING.md` now says where the repository falls short of its own method: seven older build pages predate the README standard, the later builds were made in one pass, and the independent review is a second agent session.
- Removed the code owners file, the issue forms and the pull request template. The work has one author.

## 2026-12-13

- Removed the automatic dependency update config. Dependencies are updated by hand, with the tests run.
- Front page cut to five builds to open first, with every build linked under its theme. The map moved to `docs/MAP.md`. A build is featured through `featured` in its `build.yaml`.

## 2026-12-12

- Front page says who did what: the agents wrote the code and tests, and what the owner's part was.
- Removed the tests that policed mentions of AI tools and spelled provider names in pieces. The repo-level names check stays.
- The agent controls kit got its independent review: the approval queue now checks proposer and expiry against the audit log, the audit log refuses fields added outside the hash, and the eval graders refuse empty expectations.
- Tests now run once per change: on pull requests and on `main`, not on every branch push as well. The front page badge follows `main`.
- Added agentkit: shared controls for every agent build, namely one model contract, a guard for untrusted text, an approval queue, a hash-chained audit log, an eval harness and a manifest check.
- Added annual-sales-plan: one FY2027 plan from the shared data, with target, monthly capacity, hiring plan, territory rebalance, quotas, scenarios and a sensitivity table.
- Added commission-calculator: a written compensation plan turned into config, monthly statements, locked months and payroll and accrual files that agree to the cent.
- Added funnel-reporting: a weekly funnel pack on a metric dictionary, with immature cohorts held back and small samples kept from raising false alarms.
- Added webinar-follow-up: matches registrants to accounts, scores them and queues the right follow-up for the right person on the day.
- Added order-to-fulfilment: takes paid shop orders to a print vendor and on to shipped, and sends only broken orders to an exceptions queue with a fix.
- Added weekly-cash-forecast: a 13-week collections forecast from contracts and payment history, backtested every Monday, with a ranked chase list.
- Added crm-data-quality-monitor: a daily scan of the CRM against 27 rules, with safe fixes applied, merge plans for approval and a digest for each owner.
- Added gtm-stack-audit: cost, seat use, overlap and renewal dates for an invented 22-tool revenue stack, with a consolidation plan dated at renewal.
- Added meeting-to-crm: proposes deal updates from meeting notes with a supporting quote, applies low-risk fields and asks the deal owner to approve forecast fields.
- Added inbound-lead-qualification: reads each form lead, matches it to the CRM, routes it by a written decision table and drafts a reply that a rep approves.
- Added outbound-org-maps: maps the buying committee at each target account, lists the gaps and plans the first three contacts, with openers held for approval.
- Added deal-assistant-mcp: a tool server over the CRM data with row-level permissions, an approval gate on writes, an audit log and a 60-question eval set.
- Added contract-redline-review: compares a returned customer contract with the standard template and a playbook, and routes each change to the deal owner, Legal, Finance or Security.
- Added knowledge-assistant: answers product questions only from current documents with a source for every sentence, and drafts a weekly sales note for an editor.
- Added partner-compliance-audit: checks partner applications against the onboarding requirements and audits only what changed on partner pages each month.
- Added agent-registry: a registry of every agent built from its manifest and run evidence, a written policy, a gate that fails CI on a violation, and promotion, permissions and run statistics reports.
- Rewrote the front page: a map of the builds, start-here routes, a section on how the agents are controlled and tables that say what each build does.
- Added the real-names check to `tools/check_repo.py`. The list is stored as salted hashes, with a per-path allow list for justified exceptions.
- Ran the lint pass over the new builds and removed the unused variables and imports it found.
- Refreshed the running guide, architecture page, glossary, contributing guide and security page for the agent builds and the registry.

## 2026-12-11

- Reorganised the repository. Builds with no model step moved into `workflows/`, the build with a model step into `agents/`, and the run guide and glossary into `docs/`. Each build now finds the shared data by walking up to the folder that holds `data/out/accounts.csv`, so no build depends on how deep it sits. All 1,538 existing tests pass from the new locations.
- Added `build.yaml` to each of the seven builds. It holds the question, the one-line result, the teams, the system types and the run and test commands.
- Added `tools/catalogue.py`. It writes `docs/CATALOGUE.md`, `docs/catalogue.json` and the build tables on the front page from the `build.yaml` files, and fails in CI when they are out of date.
- Added `tools/ci_matrix.py`. CI now discovers builds from `build.yaml` and runs one job per build, so a new build needs no change to the workflow.
- Added `tools/check_repo.py`: links, first-person words, dashes, key-shaped strings, build layout, file size and line endings.
- Added ruff linting and fixed the unused imports, unused variables and import order it found.
- Added `Makefile`, `CONTRIBUTING.md`, `SECURITY.md`, issue forms, a pull request template, code owners and weekly dependency updates.
- Reworded the review caveat in each build to say that thresholds are defaults for an invented company, and renamed the open-decisions section to "Decisions a team would need to make".

## 2026-12-06

- Fixes from the independent review of the existing builds, each recorded in that build's change log with the numbers before and after.

## 2026-12-01

- Added deal-to-invoice: closed deals reach finance only when billing details are ready, with a fault-injection run and a reconciliation that shows what it catches.
- Added buying-signal-routing: suppression, scoring and routing of buying signals, with a backtest against what was planted in the data.

## 2026-11-30

- Added the Nethbrook company brief and the shared synthetic data, with the list of planted patterns and the tests that find them again.
- Added quote-approval-routing: the written approval policy as one tested decision, with an exhaustive check against an independent oracle and generated CRM formulas.
- Added forecast-and-pipeline: a backtest of weighted forecast methods against the reps' own call, and the deal flags.
- Added customer-health-and-solution-priority: a health score with a backtest, and a ranking of requested solutions.
- Added segment-coverage: a test of whether each segment earns its rep coverage, with a shuffle test that sets the evidence bar.
- Added ai-account-scoring: a fit score kept in shadow mode, pre-meeting briefs from an offline stand-in, output checks and a human approval gate.
