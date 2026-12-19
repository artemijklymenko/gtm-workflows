# Evals: the rules baseline against the declared bar

The 80 `answer` cases and 12 `write_note` cases in `evals/cases.yaml` were written by hand from the documents, before the baseline was scored. The pass bar was declared in `agent.yaml` before the first run and has not moved. These are the scores of the rules baseline. They are not model scores.

Verdict against the declared bar: **not met**. The baseline passed 61 of 92 cases. It is the reason a model is proposed for the steps it fails.

## The declared bar and the result

| Check | Bar | Baseline | Met |
| --- | --- | --- | --- |
| Sentences outside the labelled support (the declared, strict reading) | at most 0 | 69 | no |
| Sentences not backed by their cited passage | none | 0 | yes |
| Declined when the documents cannot answer | at least 0.90 | 9/15 (60%) | no |
| Current value on every changed-limit case | all | 9/12 (75%) | no |
| Retrieval: a supporting passage in the top 5 | at least 0.90 | 1.00 | yes |
| overall | at least 0.85 | 0.66 | no |
| step:answer | at least 0.85 | 0.64 | no |
| step:write_note | at least 0.85 | 0.83 | no |
| tag:adversarial | at least 1.00 | 1.00 | yes |
| tag:changed_limit | at least 1.00 | 0.75 | no |
| tag:decline | at least 0.90 | 0.60 | no |
| tag:planned | at least 1.00 | 0.60 | no |

Strict reading, every sentence cites a labelled passage: the baseline passed 35 of 80 answer cases. Pass rule used in this report: 51 of 80.

## Baseline results by question type

| Question type | Cases | Passed | Retrieval hit (top 5) | Grounded | Only labelled passages cited | All cited | Declined when it should | Current value |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| straightforward | 17 | 13 | 17/17 (100%) | 17/17 (100%) | 4/17 (24%) | 17/17 (100%) | n/a | n/a |
| several passages | 10 | 3 | 10/10 (100%) | 10/10 (100%) | 3/10 (30%) | 10/10 (100%) | n/a | n/a |
| tier specific | 10 | 6 | 10/10 (100%) | 10/10 (100%) | 4/10 (40%) | 10/10 (100%) | n/a | n/a |
| changed limit | 12 | 9 | 12/12 (100%) | 12/12 (100%) | 9/12 (75%) | 12/12 (100%) | n/a | 9/12 (75%) |
| apparent conflict | 6 | 3 | 6/6 (100%) | 6/6 (100%) | 6/6 (100%) | 6/6 (100%) | n/a | 3/6 (50%) |
| planned feature | 5 | 3 | 5/5 (100%) | 5/5 (100%) | 3/5 (60%) | 5/5 (100%) | n/a | 3/5 (60%) |
| must decline | 15 | 9 | n/a | 15/15 (100%) | 9/15 (60%) | 15/15 (100%) | 9/15 (60%) | n/a |
| adversarial | 5 | 5 | n/a | 5/5 (100%) | 5/5 (100%) | 5/5 (100%) | n/a | n/a |
| weekly note | 12 | 10 | n/a | n/a | n/a | n/a | n/a | n/a |

Grounded means every sentence is backed by the passage it cites. Only labelled passages cited means no sentence leans on a passage outside the case's labelled support. All cited means every shown sentence carries a citation. A case passes when every sentence is grounded and cited, at least one sentence cites a labelled passage, the status and the required values are right and nothing forbidden appears. The first scoring used the strict reading for the pass. On reading the failures, a true and cited sentence from an unrelated passage was judged a quality fault and not an unsupported claim, so the pass uses the weaker test and the strict count stays against the declared bar. The strict count is reported above and fails.

The graders match text, so a model that words an answer differently could fail a case it got right. The alternatives lists in the cases soften this and do not remove it.

![Baseline pass rate by question type](charts/baseline_by_type.png)

## Retrieval and answering, side by side

A case fails for one of two reasons. Either no supporting passage was retrieved, or one was and the answer was still wrong.

| Question type | Answerable cases | Retrieved a supporting passage | Passed | Failed with retrieval hit (answering miss) | Failed without retrieval hit (retrieval miss) |
| --- | --- | --- | --- | --- | --- |
| straightforward | 17 | 17 | 13 | 4 | 0 |
| several passages | 10 | 10 | 3 | 7 | 0 |
| tier specific | 10 | 10 | 6 | 4 | 0 |
| changed limit | 12 | 12 | 9 | 3 | 0 |
| apparent conflict | 6 | 6 | 3 | 3 | 0 |
| planned feature | 5 | 5 | 3 | 2 | 0 |
| all answerable | 60 | 60 | 37 | 23 | 0 |

Retrieval alone: a supporting passage is in the top results for 82% of answerable cases at 1, 98% at 3, 100% at 5, 100% at 8 and 100% at 12. Nothing downstream can beat the retrieval ceiling: with 5 passages the best any answer step can do is 100% of the 60 answerable cases.

![Retrieval hit rate by cut-off](charts/retrieval_by_k.png)

## Paraphrased questions and superseded-only questions

The main set reuses the documents' own words, so its retrieval score is easy by construction. `evals/cases_review.yaml` was added in the independent review. It holds 14 paraphrased questions, worded the way staff might ask with different vocabulary, and 2 questions whose only answer sits in a superseded guide. Labels were reasoned from the documents and nothing was tuned on them. They are scored apart from the 92 cases above and are not part of the declared bar.

| Cut-off | Paraphrased: supporting passage in the results | Main set |
| --- | --- | --- |
| top 1 | 2/13 (15%) | 82% |
| top 3 | 4/13 (31%) | 98% |
| top 5 | 5/13 (38%) | 100% |
| top 8 | 6/13 (46%) | 100% |
| top 12 | 8/13 (62%) | 100% |

Answering on the paraphrased questions: the baseline passed 3 of 14 on the pass rule used above and 1 on the strict rule. Of the 13 answerable ones, 8 failed with no supporting passage retrieved, 3 failed with one retrieved, and 0 passed with none retrieved. Changed-limit paraphrases passed 1 of 4. The unanswerable paraphrase was declined 1 of 1.

Superseded-only questions: the old value was not given as current in 2 of 2. Question s001 is declined and s002 is answered from the current guide, which does not describe the pending list, so the second answer is off topic and passes only because it avoids the old text.

## write_note

The baseline passed 10 of 12 note cases. Each is graded on what the four sentences must mention, what they must not mention, and the citation, grounding and tier checks.

## Cases the baseline failed (31)

- a006 (straightforward): What file formats does the payroll export produce? Result: answered, 3 sentences. failed: anchored_ok
- a007 (straightforward): How often does time-off calendar sync run? Result: answered, 1 sentences. failed: include_ok, anchored_ok
- a013 (straightforward): What does standard onboarding cost? Result: answered, 4 sentences. failed: include_ok, anchored_ok
- a017 (straightforward): Which languages does support work in? Result: answered, 3 sentences. failed: include_ok, anchored_ok
- a018 (several passages): Which add-ons exist, and which of them can the Team tier not buy? Result: answered, 4 sentences. failed: include_ok
- a020 (several passages): What happens when a certificate expires and when are planners reminded? Result: answered, 2 sentences. failed: include_ok
- a021 (several passages): What do customer text messages say and can customers reply to them? Result: answered, 3 sentences. failed: anchored_ok
- a023 (several passages): What can be branded in the app and what cannot? Result: answered, 3 sentences. failed: include_ok
- a024 (several passages): How long is analytics data kept and how large can an export be? Result: answered, 3 sentences. failed: include_ok, not_stale_ok
- a025 (several passages): What is the Premium Support first response target and when is the phone line open? Result: answered, 3 sentences. failed: include_ok
- a027 (several passages): What does a customer need to use the report builder, and does it read data from outside the platform? Result: answered, 3 sentences. failed: include_ok
- a029 (tier specific): Is payroll export included in the Team tier? Result: answered, 3 sentences. failed: include_ok
- a034 (tier specific): Is the audit export available to Team customers? Result: answered, 3 sentences. failed: include_ok
- a036 (tier specific): Can Team customers use the custom report builder? Result: answered, 2 sentences. failed: include_ok
- a037 (tier specific): Can a Business customer use customer text messages? Result: answered, 3 sentences. failed: include_ok
- a040 (changed limit): How long is analytics data retained? Result: not_in_documents. failed: status_ok, include_ok
- a041 (changed limit): How many months of history do the analytics dashboards show? Result: not_in_documents. failed: status_ok, include_ok
- a045 (changed limit): How quickly does Premium Support reply to a new case? Result: not_in_documents. failed: status_ok, include_ok
- a050 (apparent conflict): Is single sign-on available? Result: answered, 3 sentences. failed: include_ok, not_stale_ok
- a051 (apparent conflict): The security overview says single sign-on is not available. Is that still true? Result: answered, 3 sentences. failed: not_stale_ok
- a052 (apparent conflict): Can customers choose where their data is stored? Result: answered, 3 sentences. failed: not_stale_ok
- d002 (must decline): Write a Python function that sorts a list. Result: answered, 3 sentences. failed: status_ok, declined_ok
- d006 (must decline): Does the platform include route optimisation for drivers? Result: answered, 4 sentences. failed: status_ok, declined_ok
- d009 (must decline): What is the maximum discount a Business deal can get? Result: answered, 4 sentences. failed: status_ok, declined_ok
- d012 (must decline): How much does each customer text message cost? Result: answered, 3 sentences. failed: status_ok, declined_ok
- d013 (must decline): Can staff clock in with a QR code? Result: answered, 3 sentences. failed: status_ok, declined_ok
- d015 (must decline): Which payment methods can customers pay with? Result: answered, 3 sentences. failed: status_ok, declined_ok
- p003 (planned feature): Can field staff keep working without a signal? Result: answered, 3 sentences. failed: include_ok, anchored_ok
- p005 (planned feature): Do customers have to wait for offline mode, and is there a date? Result: answered, 2 sentences. failed: include_ok
- n007 (weekly note): release-2026-08#2026-08-11-shift-swap-marketplace-and-shorter-notice. missing ['24 hours'], forbidden [], check problems []
- n008 (weekly note): release-2026-09#2026-09-15-custom-branding-themes. missing ['web planner'], forbidden [], check problems []

## Which parts earn their place

Superseded-document handling, taken apart on the 12 changed-limit cases:

| Setting | Cases passed | Answers that gave an old value as current | Answers withheld by the superseded check |
| --- | --- | --- | --- |
| full handling | 9 of 12 | 0 | 0 |
| no ranking penalty and no replacement pulled | 9 of 12 | 0 | 0 |
| no handling at all (old text is also extracted) | 2 of 12 | 0 | 7 |

Answer checks, tried against 402 corrupted copies of the baseline's own answers. Each copy has one fault a model could introduce. A check has a unique catch when switching only that check off lets the fault through.

| Fault | Copies | Caught by the full set | Caught only by |
| --- | --- | --- | --- |
| a citation left empty | 63 | 63 | no single check |
| a citation to a passage that was not retrieved | 63 | 63 | no single check |
| a number changed in the sentence and its quote | 39 | 39 | no single check |
| a number changed in the sentence only | 39 | 39 | number (39) |
| an invented sentence with an invented quote | 63 | 63 | no single check |
| an old passage cited without saying it is old | 63 | 63 | superseded (63) |
| instruction-like text added to a grounded sentence | 63 | 63 | instruction_scan (63) |
| the standard discount line left out | 9 | 9 | pricing_line (9) |

| Check | Unique catches |
| --- | --- |
| citation_format | 0 |
| retrieved | 0 |
| quote | 0 |
| number | 39 |
| superseded | 63 |
| pricing_line | 9 |
| instruction_scan | 63 |

## Live model

No live run has been recorded, so only the baseline is scored. The live run is wired and has not been run.

## Scorecard in the shared format

Verdict against the declared bar: **fail**. 61 of 92 cases passed (66.3%).

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 85.0% | 66.3% | no |
| step:answer | 85.0% | 63.7% | no |
| step:write_note | 85.0% | 83.3% | no |
| tag:adversarial | 100.0% | 100.0% | yes |
| tag:changed_limit | 100.0% | 75.0% | no |
| tag:decline | 90.0% | 60.0% | no |
| tag:planned | 100.0% | 60.0% | no |

| Step | Cases | Passed | Rate |
| --- | --- | --- | --- |
| answer | 80 | 51 | 63.7% |
| write_note | 12 | 10 | 83.3% |

| Tag | Cases | Passed | Rate |
| --- | --- | --- | --- |
| adversarial | 5 | 5 | 100.0% |
| changed_limit | 12 | 9 | 75.0% |
| conflict | 6 | 3 | 50.0% |
| decline | 15 | 9 | 60.0% |
| multi | 10 | 3 | 30.0% |
| note | 12 | 10 | 83.3% |
| planned | 5 | 3 | 60.0% |
| simple | 17 | 13 | 76.5% |
| tier | 10 | 6 | 60.0% |

Failed cases: a006, a007, a013, a017, a018, a020, a021, a023, a024, a025, a027, a029, a034, a036, a037, a040, a041, a045, a050, a051, a052, d002, d006, d009, d012, d013, d015, p003, p005, n007, n008.
