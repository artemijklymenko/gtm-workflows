# AI account research and fit scoring, with a human approval step

This build scores new accounts with transparent rules, writes a short pre-meeting brief from the account facts, checks the brief automatically, and puts a person between the output and the CRM. Nothing is written to the CRM until a human approves it.

It shows how AI can be used in sales work with controls. It does not claim any real-world result. Data is synthetic (a fictional company, Nethbrook). The design is in [DESIGN.md](DESIGN.md), written before any code.

**Shadow mode (design change, to be confirmed by Artem).** The fit score did not show lift on later deals, so it is computed and logged but not shown to reviewers, not in the brief and not written to the CRM. The bar for showing it is in `config.yaml` and DESIGN.md section 3, and `python check_promotion.py` checks it. The text below is being brought in line with this; where it still describes a visible tier, shadow mode wins.

## Status

Done:
- Fit rubric derived from closed deals, read from a reviewable file (`rubric/rubric.yaml`), running in shadow mode
- Scorer: score, tier A/B/C, top reasons in plain words (logged, not shown)
- Honest time-split evaluation with two baselines
- Output checks on briefs (schema, facts-only, limits, banned content)
- Review queue with approve, edit, reject, and an audit log (append-only by convention, not enforced)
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
  B --> C[Rubric runs in shadow mode: score logged, not shown]
  C --> D[Model writes brief from account facts only]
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

Nobody yet. The rubric has to earn it. It runs in shadow mode: score, tier and reasons are computed and written to a shadow log (account id, date, rubric version), and are not shown to a reviewer, in the brief or in the CRM. The promotion bar (all of: AUC lower bound above 0.5, A-minus-C gap lower bound above 0, beats segment-only in a paired comparison, a named sales leader signs off `reviewed_by`, on new closed deals) is written in `config.yaml` and DESIGN.md before any new data. `python check_promotion.py` evaluates it.

## The rubric and its test: inconclusive

How it is built (`acctscore/rubric.py`):
- Training history is closed new-business deals from the `in_window` cohort: 401 deals, 60 won. Expansions and pre-window deals are left out (deals lost before the window are missing from the data, so that cohort would look too good). Size cut points inside a segment come from training accounts only.
- For each attribute value, wins are compared with the wins expected from the deal's segment base rate. Points come from that ratio, shrunk toward zero. So a value only scores up if it beats its own segment.
- A value with fewer than 25 deals gets zero points. Effects below 2 points are set to zero.
- Attributes: field workers, sites, field-worker share, current tooling, hiring field staff, size within segment.

How it was tested (`acctscore/evaluate.py`): derive on the 200 deals closed before 2026-07-01, then check the 201 later deals (37 won, 18.4% win rate).

| Method | Tier A win rate | Tier C win rate | A minus C, points (95% interval) | AUC (95% interval) |
|---|---|---|---|---|
| Rubric | 15.0% (9/60) | 17.6% (15/85) | -2.6 (-14.7 to +10.2) | 0.45 (0.36 to 0.56) |
| Segment only | 26.8% (11/41) | 15.6% (19/122) | +11.3 (-3.0 to +27.1) | 0.59 (0.49 to 0.68) |
| No scoring | 18.4% | 18.4% | 0 | 0.50 |

The result is inconclusive, with the point estimate unfavourable. Tier A won less often than tier C, but the gap cannot be told apart from zero. The segment-only baseline had the higher AUC (paired difference +0.14, interval +0.01 to +0.26), but its own interval includes 0.5, and its tier A is a single segment. Other cut-off dates look similar, but those rows overlap and are not independent (all in [reports/RUBRIC_REPORT.md](reports/RUBRIC_REPORT.md), with a permutation test, within-segment AUCs and two charts). With 37 wins in the test set, only a large effect could be seen. Account attributes here are a snapshot taken after outcomes; in a real CRM a field edited after a win or loss would leak.

This is a finding, not a bug. See [VALIDATION.md](VALIDATION.md): the planted fit effects in this data are small, and a simulated perfect scorer would show a gap that excludes zero in only 27% of runs at this sample size. The shipped rubric is therefore a worked example of the method, not a usable score, which is why it runs in shadow mode. Every shadow record carries the flag "rubric has not been reviewed by a person yet".

## Controls on model output

`acctscore/checks.py` runs on every brief. Failures are returned as a list, never raised, whatever the output is (a string, None or a list is a schema failure).

- **Schema:** required fields, types, list sizes, headline length, no unknown keys.
- **Facts-only:** every capitalised name must appear in the input facts. Every number must appear in an account value, and a number next to a field noun ("300 employees", "4 sites") must equal that field. Numbers found only in the date, the id or the account notes are refused. Number words ("two hundred") are flagged. Runs on every text field, including `missing_facts`.
- **Limits:** 25 to 120 words, summary of at most 6 sentences, hype words and exclamation marks refused, English only, no HTML or markdown.
- **Banned content:** emails and phone numbers, news, competitor claims, financial claims, instruction-like phrases, any mention of a tier or score.
- **Field values are untrusted:** the facts are fenced in `<facts>`, each value is one cleaned line (no newlines, control characters or angle brackets, at most 120 characters), and the system prompt says the block is data. The retry note quotes failures as JSON data.
- **On failure:** one retry with the failures quoted as data in the prompt, then the queue with the failures shown.

**What this does and does not do.** The red team set (`eval/red_team_briefs.yaml`, run with `python eval/run_red_team.py`) has 29 bad briefs. The checks catch 22 and miss 7. The set was reconstructed from the reviewer's findings, so its counts are not the reviewer's counts. The 7 misses are listed on purpose: a fact reworded so the meaning changes, invented news in plain words, a lowercase invented person, an indirect competitor claim, empty filler, unsupported praise, and a contradiction. Pattern checks cannot see these.

The automatic checks catch crude failures and reduce reviewer load. They do not make a brief trustworthy. The human approval step is the control. A second model acting as a judge was considered and not built (DESIGN.md section 5 gives the trade-offs).

## The approval gate

What a reviewer sees (`python -m acctscore.review_cli show P-A0106`): account notes, the brief with its writer label, the check results, and the exact CRM fields that would be written. No tier or score.

Actions: approve, edit, reject.
- Reviewer must be on the list in `config.yaml`.
- Reject needs a reason.
- Edit changes brief text only. Checks run again after every edit.
- Approve is refused while checks fail.
- Every action adds one line to the audit log. The log is append-only by convention: the code only appends, but nothing stops a person with file access from editing it.
- Approval re-runs the output checks on the content being approved. A stored pass flag is never trusted.
- Approval stores a SHA-256 of the exact fields to be written plus the account id on the audit line. The writer recomputes it and refuses on a mismatch.
- Proposal ids must match `^P-[A-Za-z0-9]+$` in submit, find and the writer. Edit values are type and size checked.

What needs approval: writing the brief to the CRM. No tier or score is written. What does not: saving a draft in the queue, which changes nothing downstream. That is a design choice and is listed for Artem to confirm.

The gate in code (`acctscore/crm.py`): the writer takes only a proposal id and reads only the approved folder. It requires: the file says approved; the approver is on the reviewer allow-list (checked in the writer itself); an 'approved' audit line from an allowed reviewer; the hash on that line equals a fresh hash of the file's fields and account id; and the fields equal what the brief renders to. Tests in `tests/test_approval_gate.py` and `tests/test_queue_and_crm.py`:
- a pending or rejected proposal cannot be written;
- a file copied or edited by hand into `approved/` without a matching audit line is refused;
- (a) editing fields inside an approved file after approval is refused;
- (b) replacing an approved file's body with another account's proposal, keeping id and decision, is refused;
- (c) hand-editing `checks.passed = true` in a pending file does not get a failing brief approved;
- (d) a proposal id with `../` is refused in submit, find and the writer;
- (e) an edit with a non-string value is refused instead of crashing;
- the writer's reviewer allow-list is tested alone (a mutation that removed it now fails a test);
- the writer writes exactly the fields shown to the reviewer.

**This is a workflow control, not a security boundary.** After these fixes, changing what is written needs BOTH the approved file AND a matching audit line to be forged (`test_known_limit_forging_both_the_file_and_the_audit_line_still_works` shows it). Anyone with write access to the folders can do that. A real deployment would use CRM-side permissions and field history, with the approval recorded by the CRM and not by files.

## What broke, and how it was found

- **The rubric did not work out of sample.** Found by the time split: AUC 0.45 on later deals. Left as is and reported. The validation step then showed why (small effects, small sample, and one large wrong-signed value, legacy software at -11 against a planted slight positive).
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
python ai-account-scoring/check_promotion.py     # the promotion bar for the fit tier, on the current later deals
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
