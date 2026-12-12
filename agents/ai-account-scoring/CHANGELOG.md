# Change log

One entry per piece or fix, in order.

## 1. Design page
DESIGN.md written and committed before any code. No tests (no code).

## 2. Piece a: config and loader
Added config.yaml, `acctscore/config.py`, `acctscore/data.py`. Training history = closed (won or lost) new-business deals (inbound, outbound_sdr, partner) from the `in_window` cohort. Expansions are excluded because they are not new accounts. `pre_window` is excluded because deals lost before the window are not in the data, so its win rate would be too high. Result: 401 deals, 60 won. (An earlier draft of this line said 49 won; that was a mental sum. The loader count is 60.) Tests: 1 passed. Learned: the history is small (about 12 percent win rate), so most attribute values will have few wins.

## 3. Piece b: rubric derivation
Added `features.py` (labels per account) and `rubric.py` (wins versus wins expected from the segment base rate, shrinkage, small-sample guard, noise floor, tier cut-offs). Tests: 7 hand-computed tests passed, including one where the label equals the segment and must score 0.

## 4. Piece c: time-split evaluation
Added `evaluate.py`: derive on deals closed before 2026-07-01, test on later ones, compare with segment-only and no scoring. Tests: time-split test (flip every post-cut-off outcome, rubric unchanged) passed.
What broke: the first run of the time-split test crashed in the bootstrap (empty list when a tiny fixture had no tier A or C). Fixed: the bootstrap now returns None when a tier is empty.
First real result (not tuned afterwards): inconclusive, with the point estimate unfavourable (figures at the time: AUC 0.46, tier A 14.0% vs tier C 18.5%; superseded by entry 19). See reports/RUBRIC_REPORT.md.

## 5. Piece d: scorer
Added `scorer.py` and `derive_rubric.py`. The shipped `rubric/rubric.yaml` is derived from the same pre-cut-off deals that were evaluated, so the tested rubric is the one that runs. Tests: 5 passed.

## 6. Piece e: model interface, stand-in and prompts
Added `model_interface.py` (facts builder, prompt renderer, offline stand-in, `get_writer` that refuses to return a live writer), `prompts/system.txt`, `prompts/brief.txt`, `prompts/README.md`. The stand-in is labelled in its output metadata (`is_standin: true`). Tests: 4 passed (deterministic, labelled, missing facts not guessed, prompts fill with no placeholders left, live writer raises).
What broke: the first prompt test ended in `or True`, so it could not fail. Replaced with real checks on each placeholder.

## 7. Piece f: output checks
Added `checks.py` (schema, facts-only, limits, banned content) and `pipeline.py` (one retry, then the proposal still goes to review with failures shown). Tests: 11 passed. Bad briefs caught: invented number (85), invented person (Gonzalez), invented news ("recently announced"), over-long brief, missing field, wrong list size and type, email and phone, competitor claim, hype word, exclamation mark. A date in the facts is not mistaken for a phone number.
Limits found while writing it: a name at the very start of a sentence is only checked if the next word is capitalised, and a fact reworded in different words is not detected. Both are stated in the code and README.
Learned: the first phone regex would have matched the date 2026-11-30. Tightened to 9 or more digits before the test was written.

## 8. Piece g: review queue and CLI
Added `queue.py` and `review_cli.py`. Pending, approved and rejected folders, an append-only audit log, duplicate refusal, reviewer allow-list. Rules chosen while building: approval is refused while checks fail (edit until they pass, or reject); a reject needs a reason; edits change brief text only, never tier or score. Tests: 11 passed.

## 9. Piece h: CRM stand-in writer
Added `crm.py`. It takes only a proposal id and reads only from the approved folder; it also requires the file to say approved, an allowed approver, and a matching audit-log line. Tests: pending refused, rejected refused, a hand-copied or hand-edited file in approved/ refused (no audit line), approved written with the exact fields.

## 10. Piece i: evaluation set
Added `eval/accounts.yaml` (20 accounts: 4 clear A, 5 clear C, 5 borderline, 2 missing-field copies, 4 odd) and `eval/run_eval.py`. Result with the stand-in: tier agreement 20/20, checks passed 20/20. This is a regression check, not evidence that the tiers are right, because expected tiers were set from the rubric when the set was built. Learned while picking: 7 of the 20 hand-picked accounts were already customers, which led to a scorer flag ("already a customer"). Added in scorer.py with a test.
Learned: an account with two blank fields lands on tier B (score 0) because missing values score nothing. That pulls unknown accounts toward the middle; the flags say the score is partial.
Annotation (2026-12-01): the evaluation set now has 23 accounts and the shadow tier agreement is 23/23 (output checks 20/23 passed, 23/23 as expected). The figures above are the state at the time of this entry.

## 11. Piece j: report
Added `build_report.py`, `reports/RUBRIC_REPORT.md` and two charts. The report also shows other cut-off dates and the in-sample versus later-deal gap, so the 2026-07-01 choice cannot hide anything.
What broke: the first version had a hard-coded verdict sentence. Replaced with a sentence computed from the interval.

## 12. Demo, regression tests, field rename
Added `run_demo.py`, `tests/test_regression.py` (pins 401/60 training deals, 200/201/37 split, A and C counts, gaps, AUCs, and that the shipped rubric equals a fresh derivation), `examples/`.
What broke: the demo printed "Why it fits" above negative reasons on a tier C account, which reads wrong. Renamed the brief field `why_it_fits` to `why_this_tier` in schema, prompt, checks, stand-in, CLI and tests. Also removed `__pycache__` files that had been committed before `.gitignore` existed.

## 13. Step 3: validation against the answer key
Opened `data/PLANTED_PATTERNS.md` only after commit 8aa27df. Added `validation_power.py` (simulation with the planted tooling and hiring odds) and `tests/test_validation_helpers.py` (3 tests passed). Wrote VALIDATION.md. No change to the rubric, config or prompts after reading the key.
Annotation (2026-12-01): "only after commit 8aa27df" cannot be shown from the git history, because `data/PLANTED_PATTERNS.md` was in the repository throughout. The accurate statement is that the build was written without consulting the file; nothing in the history proves it.
Findings: of the attribute values with a planted effect and enough data, two had the right sign (spreadsheets, competitor tool), one had the wrong sign (legacy software, -11 against a planted +1.1; about 1% of simulations produce a value that low), and the hiring effect was missed. Six of nine nonzero rubric values sit on attributes with no planted effect. A perfect scorer would show an A-minus-C gap that excludes zero in only 27% of simulated runs at this sample size.
Learned: the draw of one dataset can mislead in both directions. The rubric's AUC of 0.46 (entry 19: 0.45 after the size-cut fix) is below a perfect scorer's 5th percentile, yet its own 95% interval includes 0.5, so it cannot be called worse than chance either.
Annotation (2026-12-01): after the size-cut fix, VALIDATION.md counts 8 of the rubric's 11 nonzero point values on attributes with no planted effect. "Six of nine" above is the count at the time of this entry.

## 14. Step 4: README
Wrote README.md (about 180 lines). Every number in it was copied from a run in this session (report, eval, tests, validation output). No code change.

## 15. Review fix 1: the score goes to shadow mode (design change, open decision for the owner to confirm)
Why: the time-split test gave no demonstrated lift (at the time: tier A 14.0% vs tier C 18.5%, AUC 0.46; after fix 5: 15.0% vs 17.6%, AUC 0.45). A tier that has not shown lift must not reach a rep or the CRM.
Changed: the CRM fields, the brief schema, the prompt facts, the prompts and the stand-in headline no longer contain a tier, score or reasons (`why_this_tier` is gone; the old facts keys `fit_tier`, `fit_score`, `score_reasons`, `score_flags` are gone). The rubric still runs: `acctscore/shadow.py` writes score, tier, reasons, flags, account id, date and rubric version to `review_queue/shadow_log.jsonl`. `shadow.show_to_reviewer: false` in config hides it; if switched on, the review screen shows a block labelled "Experimental. Not shown to predict wins." A new output check fails any brief that mentions a tier or score. The scorer now returns `account_notes` (customer, under 20 field workers), which are account facts and may reach the brief. The 20-account tier agreement is now a shadow check (`shadow_tier`).
Promotion bar: written in `config.yaml` (`promotion:`) and DESIGN.md section 3; `acctscore/promotion.py` and `check_promotion.py` evaluate it. On the current later deals it fails 4 of 5 conditions (saved in `reports/PROMOTION_CHECK.txt`; figures after fix 5): AUC lower bound 0.36, gap lower bound -14.7, paired AUC difference against segment-only -0.14 (interval -0.26 to -0.01), reviewed_by empty. The one pass is that none of these deals were used to derive the rubric. Sample-size estimate recorded as arithmetic, not simulation.
Annotation (2026-12-01): the paired AUC difference of -0.14 in this entry is rubric minus segment-only. The report and README give segment-only minus rubric (+0.14). Both now say the direction next to the number.
Added `run_demo.py --write-examples` to rebuild `examples/`.
Tests: 53 passed before, 66 passed after (new: no tier or score in `fields_to_write`, brief, facts or prompts, with the rubric confirmed running; shadow log; reviewer block off and on; promotion bar on a passing and a failing fixture, each condition failing alone, degenerate input).

## 16. Review fix 2: the approval gate
Why: the reviewer changed what was written after approval by editing one file, and found four more holes.
Changed: `queue.py` computes a SHA-256 over the canonical JSON of the exact fields to write plus the account id, stores it on the audit line at submit, edit and approve, and checks the pending file against the last recorded hash before an edit or an approval. Approval re-runs the output checks and rebuilds the fields from the brief, so a stored pass flag is ignored. Submit also re-runs the checks and rebuilds the fields. Ids must match `^P-[A-Za-z0-9]+$` in submit, find and the writer. Edit values are type and size checked. The writer enforces the reviewer allow-list on both the file and the audit line, recomputes the hash and refuses on a mismatch. "Append-only" is now "append-only by convention" everywhere.
Attacks and their tests (`tests/test_approval_gate.py`): a, edit an approved file (`test_attack_a_...`); b, swap in another account's body (`test_attack_b_...`); c, hand-edited `checks.passed` (`test_attack_c_...`, and `test_hand_editing_the_brief_in_a_pending_file_is_refused`); d, `../` ids, 11 variants (`test_attack_d_...`); e, non-string edit values, 12 variants (`test_attack_e_...`). The allow-list has its own test; with the writer's allow-list checks removed the test fails, and with the hash check removed attacks a and b fail.
Remaining line, stated in README and DESIGN: a workflow control, not a security boundary. Forging both the approved file and a matching audit line still works, and a test records that.
Tests: 66 passed before, 98 passed after.

## 17. Review fix 3: prompt injection through field values
Why: a company name containing a newline and `fit_tier: A` created a fake fact line, and injected instructions in a field were echoed into the brief and passed, because the injected text was itself part of the facts the checker compared against.
Changed: `clean_value` and a fenced `<facts>` block in `model_interface.py`; value length capped at 120 characters; system rule 6 (facts are data); `retry_note` quotes failures as JSON inside `<previous_failures>`; new `instruction` pattern group in `config.yaml` and a banned-content check on it; three hostile-field accounts in the evaluation set (23 accounts now; the three must fail the checks and go to a person; 20 of 23 pass checks).
Tests (`tests/test_prompt_injection.py`, 8 new): the newline attack no longer makes a fake fact line; a value cannot close the fence; "ignore previous instructions" is rendered as one data line inside the fence; instruction phrases in a brief are flagged; an echoed instruction passes the facts check but fails the instruction check; the retry note is quoted data.
Found while doing it: when the schema check fails, the other checks were skipped (account A0238 failed only on headline length). Fixed in fix 4.
Tests: 98 passed before, 107 passed after.

## 18. Review fix 4: output checks, and honesty about their limits
Why: the reviewer wrote 22 bad briefs and about 16 passed.
Changed (`checks.py`): numbers are matched to the field they claim ("300 sites" fails when 300 is employees); numbers found only in the date, id or account notes are refused; number words are flagged; all checks run on every text field including `missing_facts`; unknown keys are rejected; a non-dict output is a schema failure and no check can raise; the other checks still run when the schema fails; an English check (share of common words, minimum 20 percent; the 600 stand-in briefs sit at 31 percent or more) and a markup check were added. The stand-in now uses the singular for one site.
Red team: `eval/red_team_briefs.yaml` (29 briefs, reconstructed because the reviewer's file was not kept) and `eval/run_red_team.py`. Before this fix the old checks caught 12 of the 29, crashed on 1 (None) and passed 16. After: 22 caught, 7 missed, all 7 expected. The misses: a reworded fact, plain-words news, a lowercase invented person, an indirect competitor claim, empty filler, unsupported praise, a contradiction.
Written in README and DESIGN: the checks reduce reviewer load and do not make a brief trustworthy; the human approval step is the control; a second model as a judge was considered and not built, with trade-offs.
Tests: 107 passed before, 120 passed after (10 new in `test_checks.py`, 3 in `test_red_team.py`).

## 19. Review fix 5: evaluation write-up and one small leak
The leak: `segment_size_cuts` used every account, including accounts first seen after the cut-off. `labels_for` now takes the training deals and computes the cuts from their accounts only (the argument is required, so it cannot be forgotten). Test: `test_size_cuts_ignore_accounts_that_are_not_in_training` changes the headcount of a non-training account and the rubric does not move, and the control shows the old behaviour would have moved.
Numbers that changed after re-deriving the rubric: tier A cut-off 2 to 1; size within segment points were all 0 and are now +2 (low) and -3 (mid); later deals tier A 14.0% (7/50) to 15.0% (9/60); tier C 18.5% (15/81) to 17.6% (15/85); A-minus-C gap -4.5 (-17.1 to +8.5) to -2.6 (-14.7 to +10.2); AUC 0.46 (0.36 to 0.57) to 0.45 (0.36 to 0.56). Segment-only numbers did not change (tier A 26.8%, AUC 0.59). Ten expected shadow tiers or scores in the evaluation set were updated. Updated in README, DESIGN, VALIDATION, the report and the promotion check output. The `validation_power.py` output is identical.
Report additions (`build_report.py`): paired difference segment-only AUC minus rubric AUC (+0.14, interval +0.01 to +0.26); permutation p-values for the rubric AUC (one-sided 0.83, two-sided 0.34); within-segment AUCs; a note that the cut-off rows are nested and not independent; a note that 58 of 194 test accounts also had training deals, so intervals are slightly narrow; a note that the segment-only top tier is the single segment FS_SMB and is not validated either; the snapshot-attribute caveat. The verdict now reads "inconclusive, with the point estimate unfavourable". "Measured lift" was removed as a heading.
Tests: 120 passed before, 122 passed after.

## 20. Review fix 6: documentation honesty and style
README rewritten (135 lines, was 178). The first screen now states the two headline facts: the fit score is not validated and runs in shadow mode, and no live model has been run. Status is split into Built, Built but unproven, and Not built (Planned). Marked Planned in README and in DESIGN's diagram and tables: edits and rejections feeding the rubric and prompt, a CLI command for the CRM write, a duplicate-account check on normalised name, a "facts as of" staleness flag, the rule that an AE cannot approve their own account, reviewer-task creation, reject-rate and approve-time reports, call counts, and matching the shadow log to outcomes. DESIGN section 7 now has a Status column.
"What breaks, and how it was found" is rebuilt around six real findings: the score failing its own test, the one-file edit of an approved proposal, the bad briefs that passed, the injected field, the test that could not fail (`or True`), and the phone pattern that matched a date. Neutral voice throughout (first person removed from this log), no em dashes, no emoji, mermaid labels with special characters are quoted, the plural error for a single site is fixed in the stand-in and the examples. DESIGN section 10 now lists shadow mode with the promotion bar and the approval boundary, plus the earlier items.
`tests/test_docs.py` (5 tests) keeps these rules from slipping: the two headline facts on the first screen, the three status lists, the README length, no em dashes, emoji, first person, or the plural error for one site, quoted diagram labels, and Planned markers.
Tests: 122 passed before, 127 passed after.

## 21. Integration pass leftovers (2026-12-01)
Fixed the `reject` docstring in `acctscore/queue.py`: nothing reads rejections yet (Planned). Added the training versus later win rate note to the report and VALIDATION.md (11.5% versus 18.4%; no step carries expected wins over from training). Labelled the direction of the paired AUC difference where it is printed (report, README, VALIDATION, promotion check). Replaced "Artem" in headings and README/VALIDATION wording with "owner". Annotated entries 10, 13 and 15 with current figures. Added `requirements.txt`.

## 22. Live model run, built and switched off (2026-12-01)
Why: a key is expected later. The run is prepared so that it starts when the owner adds the secret and sets `run: true`, and so that its limits and failure criteria were written before any call. DESIGN.md section 11 was written first (committed before the code).
Added: `acctscore/live_client.py` (a brief writer behind the same contract as the stand-in, using the official `anthropic` package imported only at run time; request cap, max output tokens, timeout, one retry on a transient error, stop on the first authentication or other non-transient error; the key is read only from `ANTHROPIC_API_KEY` and scrubbed from all stored and printed text), `live/run_live.py`, `live/live_config.yaml` (model `claude-sonnet-5-5`, 46 requests, 3000 output tokens, 60 s timeout), `live/run_request.yaml` (`run: false`), `requirements-live.txt`, and `.github/workflows/ai-live-run.yml` (push to `integration` touching the request file, or manual start; commits `live/results/` with `[skip ci]`; ends after its first step when the request is not `true`). The stand-in stays the default for tests, the demo and CI. `requirements.txt` is unchanged.
Not changed: the fit score (shadow mode), the checks, the promotion bar, the red-team set, the prompts, `config.yaml`.
Model ID: `claude-sonnet-5-5` is listed as the Claude API ID for Claude Sonnet 5.5 on the Anthropic models overview page, checked 2026-12-01. No request has been sent, so the ID has not been tested against the API.
Found while building: three account ids appear twice in the eval set (field overrides), so brief files are numbered. The model may think before it answers and thinking tokens count against the output limit, so the limit is 3000 and not a few hundred.
Tests: 127 passed before, 150 passed after (`tests/test_live_run.py`: nothing runs when `run` is false or the key is missing or empty, the request cap, authentication, permission and other client errors stop the run, one retry on a transient error that counts against the cap, live output passes through the pipeline's own check call and gives the same result as running the checks directly on all 29 red-team briefs, non-JSON output is a schema failure, a sentinel key never appears in a request, a result file or a printed line, the workflow triggers, permissions, concurrency and single use of the secret, and the live code imports no `anthropic`). No test touches the network and none needs the `anthropic` package.
No live model has been run.

## 23. README first screen for a non-engineer (6 December 2026)
- Moved: the README now opens with what the build does for a revenue team, then a labelled Limits block, then the workflow diagram, then a five-bullet "What it found". The two headline limits (the fit score is not validated, no live model has been run) moved from the opening lines into the Limits block, in the same words. The "Two facts come first" opening and the paragraph about two design changes waiting for the owner were folded into that block.
- Reworded: the score being hidden is now also said as "kept hidden from reps until it passes a bar that was written down in advance". The terms AUC, point estimate and bootstrap are explained where they first appear. One long paragraph in "The rubric and its test" was split in two. The closing line about the AI coding assistant was removed from this README, since it is stated once in the top-level README. A link to VALIDATION.md and to the top-level section "What this is and is not" was added.
- Doc test changed in `tests/test_docs.py`: the rule that both headline facts appear in the first 8 lines is now a rule that the Limits block sits inside the first 30 lines and holds both facts ("not validated", "shadow mode", "no live model has been run"), and that the AI-assistant closing line is absent. The README length rule (120 to 165 lines), the three status lists, the no em dash and no first person rules are unchanged.
- Tests: counts unchanged.

## 24. README accuracy pass (6 December 2026)
- Reworded: the opener now describes the workflow as design and names the stand-ins (offline template briefs, a file standing in for the CRM, no live model run). It defines shadow mode in plain words and no longer says the score is hidden "until it passes a bar written in advance". It says the score is computed, logged and shown to nobody, and that the bar was written after the first test failed and before any new deals, and is not confirmed by the owner. The "What it found" bullet on the later-deal test gives both win rates (15.0% and 17.6%) and says the interval includes no difference. "Who decides the score" no longer says the bar was written before any new data without the first-test context.
- Moved: the heading is now "What this does for a revenue team". A glossary link is the last Limits bullet.
- Doc test changed in `tests/test_docs.py`: a new test pins the heading order (summary, Limits, diagram, What it found, Status), the glossary link above the diagram, the stand-in wording in the opener, and the absence of "Limits in short" and "written in advance".
- Tests: counts rose by one (the new doc test). No number changed.

## Company rename
Renamed the invented company; the earlier name turned out to belong to a real business.
