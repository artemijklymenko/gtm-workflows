The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

In the design, simple rules score how well a new account fits, and a short brief is written for the first meeting from the account facts. Automatic checks run on every brief, and nothing is written to the CRM until a person approves it. In this repository the briefs come from an offline template, the CRM is a file that stands in for one, and no live model has run.

The fit score runs in shadow mode: it is computed and logged, and shown to nobody. A bar that would decide when it may be shown was written after the first test failed and before any new deals. No team has confirmed that bar, and showing the score would need code that is not built.

## Limits

- **The fit score is not validated.** It runs in shadow mode: it is computed and logged, and no reviewer, brief, prompt or CRM field shows it. On later deals the test was inconclusive, and the best single estimate was unfavourable.
- **No live model has been run.** The live run has not been made yet. Briefs come from an offline template stand-in, so brief quality is unknown. A live client is built and switched off (see "How to run it live").
- Data is synthetic (a fictional company, Nethbrook). The build claims no real-world result. The approval gate is a workflow control, not a security boundary.
- Two design changes made after an independent review are open decisions: keeping the score hidden until it passes the bar, and where the approval boundary sits. Other open items are in DESIGN.md section 10.
- Terms are explained in the [glossary](../../../docs/GLOSSARY.md).

## The workflow on one page

```mermaid
flowchart TD
  A["New account"] --> B["Facts: CRM fields now. Enrichment: Planned"]
  B --> C["Rubric runs in shadow mode: score logged, not shown"]
  B --> D["Model writes brief from account facts only"]
  D --> E{"Automatic checks"}
  E -- fail --> D2["Retry once"] --> E2{"Checks again"}
  E -- pass --> F["Review queue"]
  E2 -- pass --> F
  E2 -- fail --> F
  F --> G{"Person: approve, edit or reject"}
  G -- "approve or edit" --> H["Write to CRM stand-in (function; CLI: Planned)"]
  G -- reject --> I["Nothing written"]
  H --> J["Audit log"]
  I --> J
  J -.-> K["Planned: edits and rejections feed the rubric and prompt"]
```

A failing brief is never dropped or fixed silently. It goes to the queue with the failures shown and cannot be approved until it passes (edit it, or reject it).

## What it found

- The fit score did not meet its bar. On later deals the top tier won 15.0% (9 of 60) and the bottom tier 17.6% (15 of 85). The interval for the gap (-14.7 to +10.2 points) includes no difference, so the test is inconclusive, and the best estimate is unfavourable. The score stays in shadow mode, and the bar decides when it may be shown.
- A simpler rule based on segment alone looked better, but it is not validated either: it rests on one segment and was picked after the first result was seen.
- The automatic checks catch crude failures such as invented names and numbers. Some bad briefs cannot be caught by patterns, so the person who approves is the real control.
- A review found that one file edit could change an approved proposal. The writer now checks a fingerprint of the approved content and the reviewer list itself. It is a workflow control, not a security boundary.
- A test that could not fail was found by re-reading the code, and the test files were searched for the same pattern.

The full numbers are in [reports/RUBRIC_REPORT.md](../reports/RUBRIC_REPORT.md) and [VALIDATION.md](../notes/VALIDATION.md). How the checks were built, and what they cannot show, is explained in notes/VALIDATION.md and in the top-level README section [What this is and is not](../../../README.md#what-this-is-and-is-not). The design is in [DESIGN.md](../DESIGN.md); the change log is in [CHANGELOG.md](../notes/CHANGELOG.md).

## Status

Built:
- Scorer, rubric file and time-split evaluation with two baselines.
- Shadow log of every score (account id, date, rubric version).
- Promotion bar in `config.yaml`, and `check_promotion.py` to evaluate it.
- Output checks on briefs, with a 29-brief red team set.
- Review queue (approve, edit, reject), an audit log with a content hash on submit, edit and approve lines, a CRM stand-in writer.
- Evaluation set of 23 accounts, prompts for a live model.

Built but unproven:
- The rubric (inconclusive, see below).
- The prompts. They have never run on a model.
- The live client, the run script and the `ai-live-run` workflow. They are tested only against a stub. They have never run, because no key exists.
- The output checks on real model output. They were tested on the stand-in and on hand-written bad briefs only.
- The approval gate against a real user. It is tested against the attacks found in review. It is a workflow control, not a security boundary.

Not built (Planned):
- A connection to a real CRM. A local JSON file stands in.
- Edits and rejections feeding back into the rubric and the prompt (the audit log records them; nothing reads them).
- A CLI command for the CRM write. The writer is a function that the demo calls.
- A duplicate-account check on normalised name. Only a duplicate proposal id is refused.
- A "facts as of" staleness flag. The date is in the facts; nothing flags old accounts.
- A rule that the account executive cannot approve their own account.
- Matching the shadow log to later outcomes. `check_promotion.py` reads the deal data, not the log.


## Who decides the score

Nobody yet. The rubric has to earn it. The tier becomes visible only when all of these hold on new closed deals that were not used to derive the rubric:
- the 95% lower bound of the AUC (a score of how well the rubric ranks winning deals above losing ones; 0.5 is no better than chance) is above 0.5;
- the lower bound of the tier A minus tier C win-rate gap is above 0;
- the rubric beats the segment-only baseline in a paired comparison;
- a named sales leader has signed off the rubric file (`reviewed_by`).

The bar was written after the first test failed and before any new deals, and no team has confirmed it. Showing the tier would also need a code change that is not built. `python agents/ai-account-scoring/check_promotion.py` evaluates the bar. On the current later deals it fails 4 of 5 conditions (the one pass is that these deals were not used to derive the rubric). The output is in `reports/PROMOTION_CHECK.txt`.

Sample size is an estimate, not a fact: arithmetic from the current interval width (half-width 0.10 on 201 deals), not simulated. About 600 new closed deals (about 110 wins) would be enough only if the true AUC were about 0.56 or more, and even then the chance of clearing the bar is about even. A smaller effect needs more.

## The rubric and its test

How it is built (`acctscore/rubric.py`): training history is 401 closed new-business deals from the `in_window` cohort, 60 won. Each attribute value is compared with the wins expected from its segment's base rate, shrunk toward zero. A value with fewer than 25 deals gets zero points. Size cut points use training accounts only.

How it was tested: derive on the 200 deals closed before 2026-07-01, then check the 201 later deals (37 won, 18.4%).

| Method | Tier A win rate | Tier C win rate | A minus C, points (95% interval) | AUC (95% interval) |
|---|---|---|---|---|
| Rubric | 15.0% (9/60) | 17.6% (15/85) | -2.6 (-14.7 to +10.2) | 0.45 (0.36 to 0.56) |
| Segment only | 26.8% (11/41) | 15.6% (19/122) | +11.3 (-3.0 to +27.1) | 0.59 (0.49 to 0.68) |
| No scoring | 18.4% | 18.4% | 0 | 0.50 |

The result is inconclusive, with the point estimate (the single best estimate) unfavourable. The rubric's interval includes no effect.

 The paired AUC difference, segment-only minus rubric (positive means segment-only is higher), is +0.14 (+0.01 to +0.26). The segment-only baseline is not validated either: its tier A is one segment (FS_SMB), its own interval includes 0.5, and it was picked after the rubric result was seen. Cut-off rows overlap and are not independent. Some accounts appear in both training and test, so intervals are slightly narrow. Account attributes here are a snapshot taken after outcomes. In a real CRM a field edited after a win or loss would leak.

More in [reports/RUBRIC_REPORT.md](../reports/RUBRIC_REPORT.md) (permutation test, within-segment AUCs, charts). [VALIDATION.md](../notes/VALIDATION.md) compares the result with the planted effects: they are small, and a simulated perfect scorer would show a gap that excludes zero in only 27% of runs at this sample size. The shipped rubric is a worked example of the method, not a usable score.

## Controls on model output

`acctscore/checks.py` runs on every brief and never raises. It checks schema (no unknown keys), facts-only (names, and numbers matched to the field they claim), number words, limits, banned content (contacts, news, competitor and financial claims, instruction-like phrases, any mention of a tier or score), English, and no markup. Field values are fenced in `<facts>`, cleaned to one line each, and treated as data.

The red team set (`python agents/ai-account-scoring/eval/run_red_team.py`) has 29 bad briefs, rebuilt from the reviewer's findings because the original file was not kept. Before the output-check fixes the checks caught 12, crashed on 1 and passed 16. Now they catch 22 and miss 7. The 7 misses cannot be caught by patterns: a fact reworded so the meaning changes, invented news in plain words, a lowercase invented person, an indirect competitor claim, empty filler, unsupported praise, a contradiction.

The automatic checks catch crude failures and reduce reviewer load. They do not make a brief trustworthy. The human approval step is the control. A second model as a judge was considered and not built (trade-offs in DESIGN.md section 5).

## The approval gate

A reviewer sees account notes, the brief, the check results and the exact CRM fields that would be written. No tier or score. Reviewers must be on the list in `config.yaml`. Reject needs a reason. Edit changes brief text only, and values are type and size checked.

At approval the checks run again on the content being approved. A stored pass flag is never trusted. A SHA-256 of the exact fields plus the account id goes on the audit line. The writer recomputes it, enforces the reviewer allow-list itself, and refuses on any mismatch. Ids must match `^P-[A-Za-z0-9]+$`. The audit log is append-only by convention: the code only appends, and nothing enforces it.

**The remaining line.** This is a workflow control, not a security boundary. Changing what is written now needs both the approved file and a matching audit line to be forged, and anyone with write access to the folders can do that (a test shows it). A real deployment would use CRM-side permissions and field history, with the approval recorded by the CRM and not by files.

## What breaks, and how it was found

- **The score failed its own test.** Tier A won 15.0% of later deals and tier C 17.6%. The time-split test showed it. The score moved to shadow mode, with a written promotion bar and a script that checks it.
- **One file edit changed an approved proposal.** The reviewer edited fields in the approved file and the writer wrote them. Four more holes came with it: a swapped body, a hand-set `checks.passed`, a `../` id, a non-string edit that crashed. Each now has a regression test, and the writer checks a hash and the allow-list itself.
- **Bad briefs passed.** The reviewer wrote 22 bad briefs and about 16 passed. On the rebuilt 29-brief set the old checks caught 12, crashed on 1 and passed 16. Numbers are now matched to their field, every text field is checked, and the misses that remain are documented.
- **An injected field value was echoed and passed.** A company name with a newline and `fit_tier: A` made a fake fact line, and the injected text counted as a known fact. Values are now fenced and cleaned, and an output check flags instruction-like phrases.
- **A test that could not fail.** An early prompt test ended in `or True`. Re-reading found it. It was replaced with real checks, and the test files were searched for the same pattern.
- **The phone pattern matched a date.** The date 2026-11-30 looked like a phone number. Found while designing the check tests. The pattern now needs nine or more digits.

Smaller findings are in [CHANGELOG.md](../notes/CHANGELOG.md): a crash in the resampling step used for the intervals (the bootstrap) on a tiny fixture, a size-cut leak from accounts first seen after the cut-off, 7 of 20 hand-picked accounts being existing customers, and accounts with blank fields drifting to the middle tier.

## What remains to do with a live model

1. Do the live run below, then read all briefs in `live/results/briefs/` against the `brief_must` and `brief_must_not` notes in `eval/accounts.yaml`. The run counts check failures and retries. It cannot judge quality.
2. Fix the prompts from what fails, and change the version in `config.yaml`.
3. Run in shadow mode for several weeks with no CRM writes. Track approve, edit and reject rates and time to approve.
4. Decide where approval really lives (the CRM), then map the CRM properties and replace the JSON stand-in.

## How to run it live

The run sends only the 23 synthetic accounts in `eval/accounts.yaml` to Anthropic (`claude-sonnet-5-5`, set in `live/live_config.yaml`). It is off by default and writes nothing to any CRM. The limits and the failure criteria are in DESIGN.md section 11.

1. In the repository settings, add an Actions secret named `ANTHROPIC_API_KEY`.
2. Set `run: true` in `live/run_request.yaml`.
3. Push to the `integration` branch. The `ai-live-run` workflow runs the script and commits `live/results/` back to the branch. Results: one text file per brief, `check_outcomes.csv`, `calls.csv` and `LIVE_RUN.md`.

Without the secret the script prints "ANTHROPIC_API_KEY is not set, nothing was run" and exits 0. To run locally instead: `pip install -r agents/ai-account-scoring/requirements-live.txt`, export `ANTHROPIC_API_KEY`, set `run: true`, then `python agents/ai-account-scoring/live/run_live.py`. Per run: at most 46 requests, 3000 output tokens each, and about 212,000 tokens in total.

Until a run has produced results, this README says no live model has been run. After one, only the numbers in `LIVE_RUN.md` may be quoted here. Check outcomes are not a quality score.

## Run it yourself

```
pip install -r agents/ai-account-scoring/requirements.txt
python -m pytest agents/ai-account-scoring -q
python agents/ai-account-scoring/run_demo.py            # whole pipeline with the stand-in
python agents/ai-account-scoring/check_promotion.py     # the promotion bar on the current later deals
python agents/ai-account-scoring/eval/run_eval.py       # the 23-account evaluation set
python agents/ai-account-scoring/eval/run_red_team.py   # the 29 bad briefs
python agents/ai-account-scoring/live/run_live.py       # does nothing: run is false and no key is set
cd agents/ai-account-scoring && python derive_rubric.py && python build_report.py
```

Every weight, threshold and limit is in `config.yaml`. Main paths: `rubric/rubric.yaml` (the derived rubric, to be reviewed by a person), `acctscore/` (code), `prompts/` (with `README.md` explaining each choice), `eval/`, `live/` (the switched-off live run), `reports/`, `examples/`, `tests/`.
