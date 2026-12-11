# Change log

Changes to the repository as a whole, newest first. Each build keeps its own `CHANGELOG.md` with one entry per change and the before and after numbers. Dates are the day the work was committed.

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
