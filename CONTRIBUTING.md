# How a build is made

This is the method a build in this repository is held to. It is the standard a revenue systems team would hold itself to before it let an automation touch a pipeline. The next section says where the repository itself falls short of it.

## How closely the repository follows this

- **Seven builds are older than the README standard below.** Quote approval routing, forecast and pipeline, customer health and solution priority, segment coverage, deal to invoice, buying-signal routing and AI account scoring were made between 30 November and 6 December 2026. Their pages have no "See it run", "The step to cut" or "When it stops working" section. Their change logs are long, 126 to 328 lines, because they were built and corrected over several rounds.
- **The other sixteen builds and the agent controls kit were each made in one pass** on 11 and 12 December 2026: a design page, the build, one independent review and its fixes. Their change logs are short, 14 to 22 lines, and record the review findings, not a before and after number for every step.
- **The independent review is a second AI agent session that had not seen the build being made.** No person from finance, sales or legal has reviewed any build.
- **The work has one author.** There are no code owners, issue forms or review rota, because there is nobody to route to.

## The method

1. **Design page before code.** Write `DESIGN.md` and commit it alone. It holds the business problem in five lines, the workflow on one page, the inputs and outputs, each rule with its default and its reason, the acceptance checks that the tests will turn into code, what the build does when an input is missing, late, duplicated or malformed, and what is left out. A later change to a rule updates this page first, as a dated amendment.
2. **One change per commit.** Each commit does one thing and says what. The message reads `<Build title>: <what changed>` in plain words, for example `Deal to invoice: hold invoices when the VAT number is missing`. No squashing of other people's commits.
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

`<group>` is `workflows` for a build with no model step and `agents` for a build with one. The shared library `agentkit/` is the only folder at the top level that has a `build.yaml` and is not a build in either group. The shared synthetic data is in `data/out/` and is read from the repo root, which a build finds by walking up to the folder that holds `data/out/accounts.csv`. Never hard-code the depth.

`build.yaml` is the build's entry in the catalogue and in CI. The keys are `name`, `title`, `group`, `theme`, `question`, `summary`, `headline_result`, `teams`, `systems`, `run` and `test`, and an optional `ai_step` that is `true` when the build has a model step. An optional `featured` number puts the build in the table at the top of the front page, in that place. An optional `ci` block takes `extra_steps`, `timeout_minutes`, `run_from_folder` and `skip_diff_check`. `tools/catalogue.py` validates the file, and `make check` fails when a number in `headline_result` appears in no file of the build.

## The README standard

A build page made since 11 December 2026 follows one pattern, so a reader who has seen one can skim the rest. The seven older pages open the same way (what the build does for a revenue team, limits, the workflow on one page, what it found) and then differ. A build README runs to about 120 to 160 lines, in this order.

1. A title that states the outcome in plain words, with no tool names in the title or the first paragraph.
2. **What this does for a revenue team.** At most 120 words: who has the problem, what the build does about it, what each team gets.
3. **The workflow on one page.** One mermaid flowchart of 8 to 16 nodes with plain labels.
4. **See it run.** One worked example followed from input to output, with real lines pasted from the files in `out/` or `reports/`. A doc test checks that they match.
5. **Results on the test data.** Four to seven bullets with the numbers that matter and at least one chart. It says once that the data is synthetic.
6. **How the parts work.** A table of part, what it does and where it lives.
7. **Run it.** The commands.
8. **When it stops working.** A short runbook. For each input feed and each output write: how the build notices a failure, what it does, and what a person checks first. Only failures the code handles and a test exercises.
9. **The step to cut.** The one step the build's own evidence says adds least, with the number behind it.
10. **Limits.** At most six bullets. They say that the data is synthetic, the company is invented and nothing is a real-world result.
11. **Decisions a team would need to make.** The policy choices and thresholds that are defaults here, as a numbered list.
12. **What broke while building it.** Left as one line until the independent review fills it in.

An agent build adds a section after the results, "Where the model is used, and where it is not": a table of every step, whether it is rules or a model, and why. A model belongs only where judgement is needed.

Style: short plain sentences, British spelling, no first person, no dashes used as punctuation, no filler words. A term a sales leader would not know is explained in the sentence where it first appears. Charts use one house style: a title that states the point, plain axis labels, no top or right border, and a width that stays readable on the page.

## The answer-key rule

A build that generates its own inputs plants realistic problems in them: some clean, some borderline, some noisy. What it planted goes in `answer/`, and the rules are:

- The pipeline never reads `answer/`. Only validation and accuracy reports do.
- A test proves it. One part scans the source for any read of the folder. The other runs the pipeline with the folder moved away and checks that the output is the same.
- The planted problems are not so clean that the result is trivial. The report states misses and false alarms, and marks any threshold set after the answer key was read.

## What an agent build adds

An agent build has a model step somewhere, so it follows the pattern of `agentkit/`. The model never writes to a system on its own. Untrusted input is cleaned and fenced, the model returns structured output, the output is validated and routed by rules, and a write happens only by policy or after a person approves it.

1. **A manifest.** `agent.yaml` is validated by `agentkit/manifest.py`. It names the purpose, the owner role, the risk tier and the status. It lists every tool as a read or a write, with its approval setting, and says what the agent reads and never reads. Status is `shadow` when outputs are logged and shown to nobody, and `assisted` when a person approves every output. No build is `live-with-approval` until a live run has been recorded and reviewed.
2. **Two back ends on one eval set.** A rules baseline is the default for tests, CI and `run.py`. It is written as well as a careful person could write it in an afternoon, and it never looks up the answers. A live model is wired and switched off. Both are scored on the same labelled cases in `evals/cases.yaml`, and the cases cover typical, hard, borderline, adversarial and "cannot tell" inputs. Labels come from how the input was generated, or from reasoning about the case, and never from the baseline.
3. **A pass bar declared before scoring.** The manifest states the scores a back end must reach, and the errors that are never acceptable, before any score exists. The scorecard stores the bar. A baseline that misses it is a valid result and is reported plainly. It is the case for a model on that step. Baseline scores are never shown as model scores.
4. **Approval on writes.** The page lists the actions, says which are applied and logged and which need a person, and why. A test shows a proposal approved, one rejected, one edited then approved, and one refused because it changed after approval.
5. **An audit log.** Every proposal, decision and write is logged in a hash chain, and a test verifies the chain after the run.
6. **Grounded output.** Any extracted fact carries a quote, and the quote must appear in the source. An item that fails is dropped and counted.
7. **Instruction-like input is treated as data.** The generated data holds at least three adversarial inputs, and the page shows what happened to each.
8. **A budget and a failure route.** Maximum model calls and output tokens per run are in the config, and the run stops cleanly at the cap. A model step that fails goes to a person with a reason. Nothing is dropped and nothing is guessed.
9. **Prompts as files.** Each prompt sits in `prompts/` with a short README on what it is for and what it must never do. It tells the model that fenced input is data, to answer only from the supplied material, to return the schema, and to say when it cannot tell.
10. **A live run that cannot start by accident.** `live/live_config.yaml`, `live/run_request.yaml` with `run: false`, `requirements-live.txt` and a `live_entry(client)` function, wired through `agentkit.live` and tested with a stub client. The README says the live run is wired and has not been run.
11. **Evals kept out of the pipeline.** A test proves `run.py` never reads `evals/` or `answer/`.

Do not edit `agentkit/` from an agent build. If the kit lacks something, build it in the agent's own package and say so.

## Checks a change must pass

`make check` runs the repo-level checks and must be green before a pull request.

- **Links.** Every relative link in a Markdown file must resolve.
- **Wording.** No first-person words, and no em dashes or en dashes, in Markdown files.
- **Secrets.** No string shaped like a key or token in any text file. A labelled hash is not a key.
- **Real names.** No real company or product name. The list is held as salted hashes in `tools/names_hashes.json`, so the names are not in the repo. A justified exception goes in `tools/check_repo_allow.txt`, one line per path pattern with a reason.
- **Layout.** Every build has `README.md`, `DESIGN.md`, `CHANGELOG.md`, a valid `build.yaml` and at least one `tests/test_*.py`.
- **Catalogue.** `docs/CATALOGUE.md`, `docs/catalogue.json` and the front page list match the `build.yaml` files, and each number in a `headline_result` appears in a file of the build.
- **File hygiene.** No large files, stray cache folders or wrong line endings.
- **Lint.** `ruff check .` passes.

An agent build also has to pass the registry gate, `python agents/agent-registry/check.py`, which checks its manifest and evidence against the written policy.

## Adding a build

1. Copy the layout above into `workflows/<name>/` or `agents/<name>/`. The folder name and `name` in `build.yaml` are the same. For an agent, also add `agent.yaml`, `evals/`, `prompts/` and `live/`.
2. Write `DESIGN.md` and commit it.
3. Add `build.yaml`.
4. Build in steps, with tests and a commit for each.
5. Run `python tools/catalogue.py` to update `docs/CATALOGUE.md`, `docs/catalogue.json` and the front page list. Add the build to `docs/MAP.md` by hand.
6. Run `make check`. It runs the repo checks, the catalogue check and lint, and it must be green.
7. Run the build's `test` and `run` commands from the repo root. `git status` must be clean afterwards. CI repeats this on Python 3.12 and compares generated text files, so a report that changes between runs fails the job. Chart images are not compared.
8. Open a pull request. CI runs every build's tests and run command, and the repo checks.

CI needs no edit for a new build: it reads `build.yaml`.

## Rules for every file

- The data is synthetic and the company is invented. No customer data, no personal data, no real company, product or person names. Use a generic label with the industry or the job, such as "the CRM" or "Vendor V-03, print house".
- No secrets in files. See `SECURITY.md`.
- Documents are written in short, plain sentences, in British spelling, with no first person and no dashes used as punctuation. `tools/check_repo.py` enforces the mechanical parts.
- Python 3.12 syntax only. Standard library plus PyYAML, pytest and matplotlib unless the build's design page says why not.
- Lint with `ruff check .`. Do not reformat files wholesale.
