# Running the repo

## Start here, 5 minutes

Python 3.12 or later. From the repo root:

```
pip install "pyyaml>=6.0" "pytest>=8.0" "matplotlib>=3.8" "requests>=2.31"
python -m pytest data/tests -q
cd workflows/quote-approval-routing
python -m pytest -q
python scripts/route_example.py examples/quotes/02_sales_manager_discount.json
```

The first test run checks the shared data. The next two lines run the quote approval build's tests, then route one example quote and print who must approve it and why. Nothing here contacts HubSpot or any other service.

## Run everything

`make help` lists the targets. `make install` installs everything the builds need to run offline.

| Target | What it does |
| --- | --- |
| `make test` | Tests the shared data, the tools and every build. Takes a few minutes. |
| `make run` | Runs every build's run command, including any extra steps, and so rebuilds their reports. Takes a few minutes. |
| `make test-<name>` and `make run-<name>` | The same for one build, for example `make test-deal-to-invoice`. |
| `make check` | Lint, the repo checks (links, secrets, layout) and the catalogue check. A names check also runs when `GTM_NAMES_FILE` points to a list of names to keep out of the repo; without it that check is skipped. |
| `make lint` | Lint only. |
| `make catalogue` | Rewrites `docs/CATALOGUE.md`, `docs/catalogue.json` and the front page tables from the `build.yaml` files. |

The targets read their commands from the `build.yaml` files, so a new build needs no change to the Makefile.

### The rule for every build

A build runs with `python <path>/run.py` and its tests run with `python -m pytest <path> -q`, where `<path>` is the build folder from the repo root, for example `workflows/commission-calculator`. The exact commands are in each build's `build.yaml` and in [catalogue.json](catalogue.json). Where a build differs, the file says so. Run every command from the repo root unless the list below says otherwise.

Text and CSV outputs are identical on every run. PNG charts can differ byte for byte between machines, and the CI check ignores PNG files for that reason. After a full run, `git status` can therefore list changed PNG files. Restore them with `git checkout -- '*.png'`. Each build has its own `requirements.txt`. The GitHub Actions workflow runs one job per build on Python 3.12.

### Builds that differ

- **quote-approval-routing** runs from inside its own folder in CI. Its run command is `scripts/exhaustive_check.py`, not `run.py`, and CI adds a check that the generated CRM formulas are current (`hubspot/render_formulas.py --check`). The scripts never contact a CRM.
- **segment-coverage** has a separate validation step, `python workflows/segment-coverage/validate.py`, that CI runs after `run.py`. Both are slow.
- **ai-account-scoring** runs with `run_demo.py`, not `run.py`. It also has `check_promotion.py`, which exits with code 1 on purpose. It checks the promotion bar for the fit score, and the bar is not met. An exit code of 1 there is the expected result, not an error. CI does not run it.
- **deal-to-invoice** and **buying-signal-routing** are the slowest builds. Their tests take minutes, and their `build.yaml` files set a CI time limit of 20 and 15 minutes.
- **deal-assistant-mcp** has a `serve.py` that starts its tool server for a chat client. `agents/deal-assistant-mcp/docs/CONNECT.md` explains how to connect one. The normal run does not need it.
- **agentkit** is a library. Its run command is `python -m agentkit.examples.minimal_agent`, a small example agent.
- **agent-registry** (`agents/agent-registry/`) has a policy gate, `python agents/agent-registry/check.py`. It checks every agent against the written policy and exits non-zero on a violation. CI runs it as an extra step.

## The AI agents

Every agent build under `agents/` has two back ends for its model steps, and one eval set that scores both.

- **Default: a rules baseline.** Keywords, patterns and simple scoring stand in for the model. Tests, `run.py` and CI use it. It needs no key and no network, and every number in an agent's README comes from it.
- **Live: a manual workflow, never run so far.** `.github/workflows/agents-live-run.yml` is started by hand. It takes one input, the build folder, for example `agents/meeting-to-crm`. It runs only on the `integration` or `main` branch.
- **Two switches.** The job does nothing unless the build's `live/run_request.yaml` says `run: true` and a repository secret holding the model key exists. With `run: false`, which is how every agent is committed, the job ends after its first step, and nothing is installed or called.
- **What a live run does.** It runs the build's eval set through a live model, with the call and token caps from the build's `live/live_config.yaml`. It sends synthetic cases only. It writes the recording and the scorecard to `live/results/` and commits them back to the branch. Once that folder exists, the build's README shows the recorded scorecard next to the baseline.
- **Status.** No agent has had a live run. Every score in the repo is a baseline score, and the pages say so. [How this is made](HOW-IT-IS-MADE.md) lists the guards.

ai-account-scoring keeps its own earlier live workflow, `ai-live-run.yml`. That one also starts only when its run request says `run: true`, and it has not run either.

## More detail

### The shared data

`company/` describes Nethbrook, an invented B2B SaaS business (see `company/README.md`). `data/` holds 13 tables about it: reps, segments, products, accounts, deals, deal history, weekly snapshots, customers, monthly health inputs, solutions, solution requests, quotes and quote lines. One command generates them: `python data/generate.py`. The output is deterministic, so two runs give identical files.

Behaviours were planted in the data on purpose and are listed in `data/PLANTED_PATTERNS.md`. Each build that uses the data is compared with that list, or with its own answer key, in its `notes/VALIDATION.md` or its README. Some builds set thresholds after the planted-pattern list was read. Each build marks where.

Many builds generate extra inputs on top of the shared tables, for example billing details, signals, meeting notes, contracts or webinar registrations. They write them to their own `inputs/` folder with their own seed, and keep what they planted in their own `answer/` folder. The pipeline of each build never reads that folder, and a test checks it. The quote approval build does not use the shared data.

### What every build folder holds

- `README.md`, the page to read, `DESIGN.md`, written before the code, and `notes/`, with the change log and, for most builds, a validation page.
- `build.yaml`, the build's entry in the catalogue and in CI.
- A config file (`config.yaml`, or `policy/approval_policy.yaml` for quote approvals) that holds the rules, thresholds, seed and as-of date.
- Code, and tests that run against it.
- `inputs/`, `out/` and `reports/`, generated and committed, and rebuilt by one command.
- `answer/`, the answer key, in builds that plant problems in generated inputs.
- `notes/VALIDATION.md` in most builds, which compares the result with the planted patterns or with the build's own answer key.

An agent build adds more. ai-account-scoring was built before the shared kit, so its layout differs (`eval/`, `rubric/`, `acctscore/`), and the registry build adds its manifest.

- `agent.yaml`, the manifest: purpose, owner role, risk tier, status, every tool with its approval setting, what it reads and never reads, the budget and the pass bar.
- `evals/cases.yaml`, the labelled eval set, and a scorecard of the baseline against the pass bar.
- `prompts/`, one text file per model step, with a short README.
- `live/`, with `live_config.yaml`, `run_request.yaml` and later `results/`.
- `requirements-live.txt`, the package a live run needs, kept out of the normal install.
- Queues and an audit log in `out/`, written by the run.

### Where to read next

- For the reasoning behind a build, read its `DESIGN.md`. For what went wrong, read "What broke while building it" in `notes/DETAIL.md`, and `notes/CHANGELOG.md`.
- For how the pieces fit together, read [How this is made](HOW-IT-IS-MADE.md). For the controls every agent shares, read [agentkit/README.md](../agentkit/README.md).
- For a negative result written up in full, read `agents/ai-account-scoring/notes/VALIDATION.md`.
- For a build tested by breaking its own integration on purpose, read `workflows/deal-to-invoice/README.md`. For a backtest that recovers what was planted and little else, read `workflows/buying-signal-routing/README.md`.
- For the data and what was hidden in it, read `data/README.md` and `data/PLANTED_PATTERNS.md`.

### What the repo does not show

- One build's calculated fields ran in a HubSpot developer test account with test records: quote-approval-routing, 44 seeded quotes, all matching the Python engine. Nothing ran against a production CRM or real data.
- No approval workflow exists in that account. Nothing in HubSpot reads the approval result yet. The credit cases were not tested there.
- The target-account play in outbound org maps is also built in n8n. It ran twice by hand on pinned sample data, with no credentials attached.
- The other builds write files, not CRM records. The CRM, finance system, signal feeds, mailbox and rep responses are stand-ins or simulations. The approval queue in each agent build is a folder of files. It shows the control, and it is not an identity-backed system.
- No live AI model has been run, for any agent. The live runs are wired and switched off, so every agent score is a rules baseline score and says nothing about what a model would score.
- No agent has been used by a real team. The registry's statuses come from files and tests, not from use.
- All findings are about synthetic data. Samples are small, and the planted behaviours are cleaner than real ones.
