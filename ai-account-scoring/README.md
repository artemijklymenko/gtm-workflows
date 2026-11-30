# AI account research and fit scoring, with a human approval step

This build scores new accounts with transparent rules, writes a short pre-meeting brief from the account facts, checks the brief automatically, and puts a person between the output and the CRM. Nothing is written to the CRM until a human approves it.

It shows how AI can be used in sales work with controls. It does not claim any real-world result. Data is synthetic (a fictional company, Nethbrook). The design is in [DESIGN.md](DESIGN.md), written before any code.

## Status

Done:
- Fit rubric derived from closed deals, read from a reviewable file (`rubric/rubric.yaml`)
- Scorer: score, tier A/B/C, top reasons in plain words
- Honest time-split evaluation with two baselines
- Output checks on briefs (schema, facts-only, limits, banned content)
- Review queue with approve, edit, reject, and an append-only audit log
- Approval gate on the CRM write, with a test that proves it
- Evaluation set of 20 accounts, and the prompts for a live model

Not done:
- **No live model has been run.** There was no API key. The brief writer is an offline stand-in: a fixed template, labelled as a stand-in in its output.
- The prompts have never been tried on a model. Brief quality is unknown.
- No CRM connection. A local JSON file stands in for the CRM.

## The workflow

```mermaid
flowchart TD
  A[New account] --> B[Facts: CRM fields now; enrichment and research later]
  B --> C[Rules-based fit score with reasons, from rubric file]
  C --> D[Model writes brief from those facts only]
  D --> E{Automatic checks}
  E -- fail --> D2[Retry once] --> E2{Checks again}
  E -- pass --> F[Review queue]
  E2 -- pass --> F
  E2 -- fail --> F
  F --> G{Person: approve, edit or reject}
  G -- approve or edit --> H[Write to CRM]
  G -- reject --> I[Nothing written]
  H --> J[Audit log]
  I --> J
  J --> K[Edits and rejections feed the rubric and prompt]
```

A failing brief is never dropped or fixed silently. It goes to the queue with the failures shown, and it cannot be approved until it passes (edit it, or reject it).

## Who decides the score

The rubric decides, not the model. The model writes the brief and explains the tier it was given.

- The score drives routing, so the same account must get the same score on Monday and Tuesday. Rules do that. A model may not.
- A rep can be told the reason in one sentence: "current tooling: spreadsheets (+3 points)".
- Every weight is in one file that a person can read, edit and sign off.

What this gives up: a model can read signals that rules cannot. The brief has a "signal to consider" field for that. A human decides whether it matters. It never changes a score silently.

## The rubric and its measured lift

How it is built (`acctscore/rubric.py`):
- Training history is closed new-business deals from the `in_window` cohort: 401 deals, 60 won. Expansions and pre-window deals are left out (deals lost before the window are missing from the data, so that cohort would look too good).
- For each attribute value, wins are compared with the wins expected from the deal's segment base rate. Points come from that ratio, shrunk toward zero. So a value only scores up if it beats its own segment.
- A value with fewer than 25 deals gets zero points. Effects below 2 points are set to zero.
- Attributes: field workers, sites, field-worker share, current tooling, hiring field staff, size within segment.

How it was tested (`acctscore/evaluate.py`): derive on the 200 deals closed before 2026-07-01, then check the 201 later deals (37 won, 18.4% win rate).

| Method | Tier A win rate | Tier C win rate | A minus C, points (95% interval) | AUC (95% interval) |
|---|---|---|---|---|
| Rubric | 14.0% (7/50) | 18.5% (15/81) | -4.5 (-17.1 to +8.5) | 0.46 (0.36 to 0.57) |
| Segment only | 26.8% (11/41) | 15.6% (19/122) | +11.3 (-3.0 to +27.1) | 0.59 (0.49 to 0.68) |
| No scoring | 18.4% | 18.4% | 0 | 0.50 |

The rubric shows no lift on later deals. Tier A did not win more often than tier C, and the gap cannot be told apart from zero. The segment-only baseline did better, though its interval also includes zero. Other cut-off dates also show no clear lift (all in [reports/RUBRIC_REPORT.md](reports/RUBRIC_REPORT.md), with win-rate tables and two charts). With 37 wins in the test set, only a large effect could be seen.

This is a finding, not a bug. See [VALIDATION.md](VALIDATION.md): the planted fit effects in this data are small, and a simulated perfect scorer would show a gap that excludes zero in only 27% of runs at this sample size. The shipped rubric is therefore a worked example of the method, not a usable score. The build is honest about that in its flags: every scored account carries "rubric has not been reviewed by a person yet".

## Controls on model output

`acctscore/checks.py` runs on every brief. Failures are returned as a list, never raised.

- **Schema:** required fields, types, list sizes, headline length.
- **Facts-only:** every number and every capitalised name must appear in the input facts. A name at the very start of a sentence is only checked when the next word is capitalised, and a fact reworded in other words is not detected. These limits are written in the code.
- **Limits:** 25 to 120 words, summary of at most 6 sentences, hype words and exclamation marks refused.
- **Banned content:** emails and phone numbers, news ("recently announced"), competitor claims, financial claims.
- **On failure:** one retry with the failures listed in the prompt, then the queue with the failures shown.

Bad briefs the tests confirm are caught (`tests/test_checks.py`):

| Bad brief | Caught by |
|---|---|
| Invented number ("85 depots") | facts-only |
| Invented person ("Maria Gonzalez") | facts-only |
| Invented news ("recently announced a new depot") | banned content |
| Over-long brief | limits |
| Missing field | schema |
| Wrong list size or type | schema |
| Email and phone number | banned content |
| Competitor claim ("unhappy with its vendor") | banned content |
| Hype word and exclamation mark | limits |

A good brief passes, a date in the facts is not mistaken for a phone number, and the retry path is tested both when it fixes the problem and when it does not.

## The approval gate

What a reviewer sees (`python -m acctscore.review_cli show P-A0106`): tier and score, the reasons, flags, the brief with its writer label, the check results, and the exact CRM fields that would be written.

Actions: approve, edit, reject.
- Reviewer must be on the list in `config.yaml`.
- Reject needs a reason.
- Edit changes brief text only. Tier and score come from the rubric and cannot be edited. Checks run again after every edit.
- Approve is refused while checks fail.
- Every action adds one line to an append-only audit log.

What needs approval: writing the tier, score, reasons and brief to the CRM. What does not: saving a draft in the queue, which changes nothing downstream. That is a design choice and is listed for Artem to confirm.

The gate in code (`acctscore/crm.py`): the writer takes only a proposal id and reads only the approved folder. It also requires the file to say approved, the approver to be an allowed reviewer, and a matching "approved" line in the audit log. Tests in `tests/test_queue_and_crm.py`:
- a pending proposal cannot be written, even when the writer is called directly;
- a rejected proposal cannot be written;
- a pending file copied by hand into `approved/` is refused;
- a file edited by hand to say approved, with no audit line, is refused;
- an approved proposal is written with exactly the fields shown to the reviewer.

The check is a design control, not a security boundary: someone with write access to the folders could forge both the file and the log. A real deployment would put the gate in the CRM workflow.

## What broke, and how it was found

- **The rubric did not work out of sample.** Found by the time split: AUC 0.46 on later deals. Left as is and reported. The validation step then showed why (small effects, small sample, and one large wrong-signed value, legacy software at -11 against a planted slight positive).
- **The bootstrap crashed on a tiny test fixture** with no tier A deals. Found by the time-split test. Fixed to return no interval.
- **A test that could not fail.** The first prompt test ended in `or True`. Found on re-reading. Replaced with real checks.
- **Phone pattern matched a date.** Found while designing the check tests. Tightened to nine or more digits.
- **"Why it fits" printed above negative reasons** on a tier C account in the demo. The field was renamed `why_this_tier` in schema, prompt, checks and tests.
- **Accounts that are already customers** turned up in the hand-picked eval set (7 of 20). Added a scorer flag and a test.
- **Missing fields pull an account to the middle.** A copy of an account with two blank fields scored 0 and tier B. The flags say the score is partial. A real deployment should probably send these to a human before tiering.
- **Compiled cache files were committed** before `.gitignore` existed. Removed.
- **The answer key showed the rubric kept noise:** 6 of its 9 nonzero point values sit on attributes with no planted effect, and the hiring effect was missed.

## What was cut and why

- Letting the model set the score: not stable, not explainable.
- Autonomous CRM writes: no control point.
- Web scraping: legal and quality risk, and there is no network in this build.
- An agent framework: one fixed pipeline is easier to test and explain.

## What remains to do with a live model

1. Decide the provider and model, and store the key outside the repo (an environment variable).
2. Write one live writer with the same contract as the stand-in: `writer(facts, cfg, retry_note) -> dict` (`acctscore/model_interface.py`). Use `render_prompts` for the text. Treat unparseable output as a failed schema check.
3. Run `eval/run_eval.py` with it. Read all 20 briefs against the `brief_must` and `brief_must_not` notes in `eval/accounts.yaml`. Count check failures and retries.
4. Fix the prompts (`prompts/`) from what fails, and change the version in `config.yaml`. Re-run the eval after each change.
5. Review and sign off the rubric with Artem and a sales manager. Fill `reviewed_by` in `rubric/rubric.yaml`. Consider a smaller rubric (tooling and hiring only) and re-test it.
6. Run in shadow mode for several weeks: briefs in the queue, no CRM writes. Track approve, edit and reject rates, and time to approve.
7. Map the CRM properties and the reviewer task (DESIGN.md section 9), then switch the writer from the JSON stand-in to the CRM.
8. Check privacy: no personal contact data in facts or briefs.

## Run it yourself

```
pip install pyyaml matplotlib pytest
python ai-account-scoring/run_demo.py            # whole pipeline with the stand-in
python -m pytest ai-account-scoring/tests -q     # tests
python ai-account-scoring/eval/run_eval.py       # the 20-account evaluation set
cd ai-account-scoring && python derive_rubric.py # re-derive rubric/rubric.yaml
cd ai-account-scoring && python build_report.py  # rebuild reports/
cd ai-account-scoring && python -m acctscore.review_cli list
```

Every weight, threshold and limit is in `config.yaml`. Files:

| Path | What it is |
|---|---|
| `config.yaml` | all numbers |
| `rubric/rubric.yaml` | the derived rubric, to be reviewed and edited by a person |
| `acctscore/` | loader, features, rubric, evaluation, scorer, model interface, checks, queue, CRM stand-in, review CLI |
| `prompts/` | system and brief prompts, with `README.md` explaining each choice |
| `eval/` | 20-account set and runner |
| `reports/` | generated rubric report and charts |
| `examples/` | one pending, one approved, one rejected proposal and an audit log |
| `tests/` | unit tests on small hand-made fixtures, the approval-gate tests, the time-split test, regression pins |

Built with an AI coding assistant. The change log lists every change in order.
