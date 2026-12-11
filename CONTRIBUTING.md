# How a build is made

Every build in this repository follows the same method. The method is the standard a revenue systems team would hold itself to before it let an automation touch a pipeline. A change that skips a step is not ready to merge.

## The method

1. **Design page before code.** Write `DESIGN.md` and commit it alone. It holds the business problem in five lines, the workflow on one page, the inputs and outputs, each rule with its default and its reason, the acceptance checks that the tests will turn into code, what the build does when an input is missing, late, duplicated or malformed, and what is left out. A later change to a rule updates this page first, as a dated amendment.
2. **One change per commit.** Each commit does one thing and says what. The message reads `<Build title>: <what changed>` in plain words, for example `Deal to invoice: hold invoices when the VAT number is missing`. No trailers, no squashing of other people's commits.
3. **Before and after numbers.** Every change adds a dated line to the build's `CHANGELOG.md` with the numbers before and after, taken from a run. A change that moves no number says so.
4. **Tests with the code.** Each rule gets a test on its own. Add tests for the end-to-end run, for the failure inputs (missing file, empty file, malformed row, duplicate, out-of-range value), and for the report files. Where money or routing is decided, a second, separately written implementation checks the first.
5. **Generated files are rebuilt, not edited.** Reports, queues and charts come from the build's run command. After a change, run it again and commit the result. The run is deterministic: one seed in the config, no wall clock, no unordered iteration in output.
6. **An independent review before a build is listed.** A reviewer who did not write the build runs it, reads the claims against the files, and tries to break it. The findings and fixes go in the change log and in the README section "What broke while building it". A build is added to the catalogue only after that.
7. **True claims only.** Every number in a README comes from a file the code wrote, and a doc test fails when they disagree. Nothing is presented as a real-world result. A design target is labelled as one.

## What a build contains

```
<group>/<name>/
  README.md  DESIGN.md  CHANGELOG.md  build.yaml
  config.yaml            every rule, threshold, seed and the as-of date
  requirements.txt       only what the build imports
  run.py                 one command that rebuilds inputs, outputs and reports
  <package>/             small modules, one job each
  inputs/  out/  reports/   generated, committed
  answer/                answer key, if the build plants problems, never read by the pipeline
  tests/                 conftest.py adds the build folder to sys.path
```

`<group>` is `workflows` for a build with no model step and `agents` for a build with one. The shared synthetic data is in `data/out/` and is read from the repo root, which a build finds by walking up to the folder that holds `data/out/accounts.csv`. Never hard-code the depth.

`build.yaml` is the build's entry in the catalogue and in CI. The keys are `name`, `title`, `group`, `theme`, `question`, `summary`, `headline_result`, `teams`, `systems`, `run` and `test`. An optional `ci` block takes `extra_steps`, `timeout_minutes`, `run_from_folder` and `skip_diff_check`. `tools/catalogue.py` validates the file, and `make check` fails when a number in `headline_result` appears in no file of the build.

## Adding a build

1. Copy the layout above into `workflows/<name>/` or `agents/<name>/`. The folder name and `name` in `build.yaml` are the same.
2. Write `DESIGN.md` and commit it.
3. Add `build.yaml`.
4. Build in steps, with tests and a commit for each.
5. Run `python tools/catalogue.py` to update `docs/CATALOGUE.md`, `docs/catalogue.json` and the front page table.
6. Run `make check`. It runs the repo checks, the catalogue check and lint, and it must be green.
7. Run the build's `test` and `run` commands from the repo root. `git status` must be clean afterwards. CI repeats this on Python 3.12 and compares generated text files, so a report that changes between runs fails the job. Chart images are not compared.
8. Open a pull request. The template lists the checklist.

CI needs no edit for a new build: it reads `build.yaml`.

## Rules for every file

- The data is synthetic and the company is invented. No customer data, no personal data, no real company, product or person names. Use a generic label with the industry or the job, such as "the CRM" or "Vendor V-03, print house".
- No secrets in files. See `SECURITY.md`.
- Documents are written in short, plain sentences, in British spelling, with no first person and no dashes used as punctuation. `tools/check_repo.py` enforces the mechanical parts.
- Python 3.12 syntax only. Standard library plus PyYAML, pytest and matplotlib unless the build's design page says why not.
- Lint with `ruff check .`. Do not reformat files wholesale.
