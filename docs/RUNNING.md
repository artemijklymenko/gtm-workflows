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

`make help` lists the shortcuts. `make test` and `make run` go through every build using the commands in each `build.yaml`, `make test-<name>` and `make run-<name>` do one build, and `make check` runs the repo checks, the catalogue check and lint. The commands below are the same ones written out.

Python 3.12 or later. One install line, from the repo root:

```
pip install "pyyaml>=6.0" "pytest>=8.0" "matplotlib>=3.8" "requests>=2.31"
```

Tests and report regeneration for each build, from the repo root:

```
# data (13 tables, deterministic)
python -m pytest data/tests -q
python data/generate.py

# quote approvals (run inside its folder; these commands never contact HubSpot)
cd workflows/quote-approval-routing
python -m pytest -q
python scripts/exhaustive_check.py
python hubspot/render_formulas.py --check
cd ..

# forecast and pipeline
python -m pytest workflows/forecast-and-pipeline -q
python workflows/forecast-and-pipeline/run.py

# customer health and solution priority
python -m pytest workflows/customer-health-and-solution-priority -q
python workflows/customer-health-and-solution-priority/run.py

# segment coverage (run.py about 75 s, validate.py about 45 s)
python -m pytest workflows/segment-coverage/tests -q
python workflows/segment-coverage/run.py
python workflows/segment-coverage/validate.py

# AI account scoring
python -m pytest agents/ai-account-scoring -q
python agents/ai-account-scoring/run_demo.py
python agents/ai-account-scoring/check_promotion.py   # exits with code 1 on purpose, see the note below

# deal to invoice (the tests take about 3 to 4.5 minutes, run.py about 75 s to 2 minutes)
python -m pytest workflows/deal-to-invoice -q
python workflows/deal-to-invoice/run.py

# buying signal routing (the tests take about 100 to 205 s, run.py about 38 to 58 s)
python -m pytest workflows/buying-signal-routing -q
python workflows/buying-signal-routing/run.py
```

Text and CSV outputs are identical on every run. PNG charts can differ byte for byte between machines, and the CI check ignores PNG files for that reason. After a full run, `git status` can therefore list changed PNG files. Restore them with `git checkout -- '*.png'`. Each build has its own `requirements.txt`. The GitHub Actions workflow runs one job per build on Python 3.12.

`python agents/ai-account-scoring/check_promotion.py` exits with code 1 on purpose. It checks the promotion bar for the fit score, and the bar is not met. An exit code of 1 there is the expected result, not an error.

## More detail

### The shared data

`company/` describes Nethbrook, an invented B2B SaaS business (see `company/README.md`). `data/` holds 13 tables about it: reps, segments, products, accounts, deals, deal history, weekly snapshots, customers, monthly health inputs, solutions, solution requests, quotes and quote lines. One command generates them: `python data/generate.py`. The output is deterministic, so two runs give identical files.

Behaviours were planted in the data on purpose and are listed in `data/PLANTED_PATTERNS.md`. Each build that uses the data is compared with that list, or with its own answer file, in its `VALIDATION.md`. The quote approval build does not use the data. deal-to-invoice and buying-signal-routing use the shared tables and generate their own extra inputs on top (billing details and edits for one, signals and rep leave for the other). Both write them to their own `inputs/` folder, with their own seed, and keep what they planted in their own `answer/` folder. The pipeline of each build never reads its answer file, and tests check that. Some builds set thresholds after the planted-pattern list was read. Each build marks where.

### What every build folder holds

- `DESIGN.md`, written before the code in every build except quote-approval-routing. Later changes are dated amendments.
- A config file (`config.yaml`, or `policy/approval_policy.yaml` for quote approvals) that holds the rules and thresholds.
- Code, and tests that run against it.
- Generated reports, rebuilt by one command.
- `VALIDATION.md`, which compares the result with the planted patterns or with the build's own answer file (the builds that use the data).
- `CHANGELOG.md`, which lists every change in order with before and after numbers.
- A "What breaks, and how it was found" section in the README.

### Where to read next

- For the reasoning behind a build, read its `DESIGN.md`. For what went wrong, read the "What breaks" section and the `CHANGELOG.md`.
- For a negative result written up in full, read `agents/ai-account-scoring/VALIDATION.md`.
- For a build tested by breaking its own integration on purpose, read `workflows/deal-to-invoice/README.md`. For a backtest that recovers what was planted and little else, read `workflows/buying-signal-routing/README.md`.
- For the data and what was hidden in it, read `data/README.md` and `data/PLANTED_PATTERNS.md`.

### What the repo does not show

- One build's calculated fields ran in a HubSpot developer test account with test records: quote-approval-routing, 44 seeded quotes, all matching the Python engine. Nothing ran against a production CRM or real data.
- No approval workflow exists. Nothing in HubSpot reads the approval result yet. The credit cases were not tested there.
- The other builds write files, not CRM records. Their finance system, signal feeds and rep responses are stand-ins or simulations.
- No live AI model has been run. The brief writer uses an offline stand-in, so brief quality is unknown. The live path in ai-account-scoring is built and switched off.
- All findings are about synthetic data. Samples are small, and the planted behaviours are cleaner than real ones.
