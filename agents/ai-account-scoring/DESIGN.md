# Design: AI account research and fit scoring, with a human approval step

First written before any code, then revised after an independent review (see notes/CHANGELOG.md). Items not yet built are marked Planned. Section 10 lists what is waiting for a decision.

## 1. The problem in three lines
- A new account appears (inbound lead or SDR target). Sales needs to know how good a fit it is and needs a short brief before the first meeting.
- Doing this by hand is slow and uneven. Handing it to a language model with no controls puts invented facts and unexplained scores into the CRM.
- This build does both jobs and puts a person between the AI and the CRM. Nothing is written until a human approves it.

## 2. The workflow
```mermaid
flowchart TD
  A["New account"] --> B["Gather facts: CRM fields now. Enrichment and public research: Planned"]
  B --> C["Rubric runs in shadow mode: score logged, not shown"]
  B --> D["Model writes the brief from account facts only"]
  D --> E{"Automatic checks on model output"}
  E -- fail --> D2["Retry once"] --> E2{"Checks again"}
  E2 -- fail --> F
  E -- pass --> F["Review queue, failures shown to reviewer"]
  E2 -- pass --> F
  F --> G{"Person: approve, edit or reject"}
  G -- "approve or edit" --> H["Write to CRM stand-in (a function; CLI command: Planned)"]
  G -- reject --> I["Nothing written"]
  H --> J["Audit log"]
  I --> J
  J -.-> K["Planned: edits and rejections reviewed, rubric and prompt updated"]
```

## 3. The key decision: who decides the score
**Now: nobody yet. The rubric must earn it.** (Changed after the time-split test. Earlier text here said the rules decide and the model explains. The test did not support showing the score.)

What happened: on later deals, tier A won 15.0% (9 of 60) and tier C won 17.6% (15 of 85), AUC 0.45 (95% interval 0.36 to 0.56). That is inconclusive, with the point estimate unfavourable. A segment-only baseline had AUC 0.59, and its interval also includes 0.5; its top tier is a single segment and is not validated either. A tier that has not shown lift must not reach a rep or the CRM, because a rep will act on it.

So the build runs in **shadow mode**:
- The rubric still runs on every account. Its score, tier, reasons, flags, the account id, the date and a rubric version go to a shadow log (`review_queue/shadow_log.jsonl`), so outcomes can be matched later.
- The score and tier are not in the brief, the model prompt, the facts the model sees, the reviewer screen or the CRM fields. A config switch `shadow.show_to_reviewer` (default false) adds one block to the reviewer screen, labelled "Experimental. Not shown to predict wins." It is never written to the CRM.
- The brief is built from account facts only: tooling, sites, hiring, size, segment. The stand-in and the prompts never mention a tier.

**Promotion bar** (written here and in `config.yaml` before any new data; `check_promotion.py` evaluates it). The tier becomes visible only when ALL hold, on new closed deals that were not used to derive the rubric:
1. the 95% lower bound of the AUC is above 0.5;
2. the 95% lower bound of the tier A minus tier C win-rate gap is above 0;
3. the rubric beats the segment-only baseline in a paired comparison (lower bound of the AUC difference above 0);
4. a named sales leader has signed off the rubric file (`reviewed_by`).
Showing the tier would also need a code change that is not built. Meeting the bar does not switch anything on by itself.

Sample size needed: an estimate, not a fact. It is arithmetic from the current AUC interval (half-width about 0.10 on 201 later deals), scaled by 1/sqrt(deals). It is not simulated. If the true AUC were 0.56, about 600 new closed deals (about 110 wins at the current win rate) would bring the lower bound to 0.5, and the chance of clearing it would still be about even. A smaller true effect needs more. `check_promotion.py` prints the figures from the current run.

What was lost: a model can read signals that rules cannot. The brief keeps a "signal to consider" field for that. A human decides whether it matters. It never changes anything silently.

## 4. The fit rubric
- **Attributes:** field workers, number of sites, field-worker share of headcount, current tooling, hiring field staff, and company size within its segment. Source and country are left out (source is a deal property, not an account fact; country is a weak, many-valued field for a few hundred deals).
- **Weights from history:** from closed deals, for each attribute value, compare actual wins with the wins expected from that deal's segment base rate. Points come from the log of (wins + prior) / (expected + prior). Within-segment comparison means the rubric can only score a value up if accounts with it beat other accounts in the same segment.
- **Training history:** new-business deals created in the data window and already closed. Open deals, expansions and pre-window deals are excluded (pre-window history is survivorship-biased: early losses are missing).
- **Small-sample guard:** a value with fewer than the minimum number of deals gets zero points and is marked "not enough data". Points are shrunk toward zero by the prior and capped.
- **Tiers:** score starts at 0, points add up. A, B and C use cut-offs written into the rubric file. They come from score quantiles on the training deals and are reviewed by a person. Size cut points inside a segment come from the training deals' accounts only.
- **Not re-learning segment:** the expected-wins step removes segment. The report also compares the rubric with a segment-only baseline. If the rubric does not beat it, the report says so.
- The scorer reads `rubric/rubric.yaml`. It does not re-derive on every run.

## 5. Controls on the model output
- Structured output with a schema (fixed fields, fixed types). Unknown extra keys are rejected. A non-dict output is a schema failure. The checks never raise.
- Facts-only check: every capitalised name in the brief must appear in the input facts. Every number must appear in an account value (not only in the date, the id or the account notes), and where a number sits right before a noun for a field ("300 employees", "4 sites", "120 field workers") it must equal that field. Number words ("two hundred") are flagged because they cannot be checked.
- The banned-content, facts and limit checks run on every text field, including `missing_facts`.
- Length and tone limits (word counts, no hype words, no exclamation marks). English only (a rough share-of-common-words test). No HTML or markdown.
- Banned content: emails and phone numbers, news, competitor claims, financial claims, instruction-like phrases addressed to the system.
- No score in the brief: any mention of a tier or score fails (shadow mode).
- Field values are untrusted text. The facts block is fenced (`<facts>`), each value is one cleaned line (no newlines, control characters or angle brackets, capped length), and the system prompt says text in the block is data. The retry note quotes failures as JSON data. None of this makes a hostile value harmless; a person still approves.
- On failure: retry once. If it fails again, the proposal still goes to the review queue with the failures shown. A failing brief is never silently dropped or silently fixed.

**What the checks are, and are not.** They are pattern checks. They catch crude failures (an invented number, a number moved to the wrong field, a capitalised invented name, an email, a banned phrase, the wrong language, markup) and reduce the reviewer's load. They do not make a brief trustworthy. `eval/red_team_briefs.yaml` holds 29 bad briefs, each labelled with what is wrong and whether the checks are expected to catch it; `eval/run_red_team.py` prints caught and missed, and the tests pin the result. Seven are missed on purpose, because no pattern can see them: a fact reworded so its meaning changes, news written in plain words, a lowercase invented person, an indirect competitor claim, empty filler, unsupported praise, and a contradiction. The human approval step is the control.

**Considered and not built: a second model as a judge.** A second model could read the brief against the facts and catch reworded facts, filler and contradictions that patterns miss. Trade-offs: it adds cost and latency on every brief; it is non-deterministic, so the same brief could pass today and fail tomorrow; its mistakes are likely to correlate with the writer's, so it may share the same blind spots; it can be prompt-injected through the same field values; it would need its own evaluation set to know how often it is right; and it can make reviewers trust the brief more than they should, which is the opposite of the goal. If added, it should flag for a person, never approve, and be measured against the red team set first.

## 6. The approval step
- Reviewer sees: account notes, the brief, check results, and the exact fields that would be written. The shadow score is hidden unless `shadow.show_to_reviewer` is on.
- Actions: approve, edit (then approve), reject with a reason. Every action needs a reviewer name.
- Who can approve: a list of named reviewers in config (RevOps, sales managers). Planned, not built: the AE who owns the account cannot approve their own proposal. The code has no account owner field; only the allow-list exists (see section 10).
- Needs approval: writing the brief to the CRM record. No tier or score is written at all while the rubric is in shadow mode. Does not need approval: saving a draft brief in the review queue, which only the reviewer and AE see. This is a design choice: a draft changes nothing downstream.
- Audit record: one line per action with time, reviewer, proposal id, action, reason, and a SHA-256 of the exact fields to be written plus the account id. The log is append-only by convention: the code only appends, nothing enforces it.
- At approval the output checks are run again on the content being approved (a stored pass flag is never trusted), and the pending file must match the hash last recorded by the tool. The CRM writer recomputes the hash from the approved file and enforces the reviewer allow-list itself. Proposal ids must match `^P-[A-Za-z0-9]+$` everywhere. Edit values are type and size checked.
- **The remaining line.** This is a workflow control, not a security boundary. Changing what is written needs both the approved file and a matching audit line to be forged. Anyone with write access to the folders can do that. A real deployment would use CRM-side permissions and field history, with the approval recorded by the CRM and not by files. The writer writes exactly the fields shown to the reviewer: that is enforced by the hash and by rebuilding the fields from the brief.

## 7. What breaks first and how it would be found
| Risk | How it would be found | Status |
|---|---|---|
| Model invents facts | Facts-only check | Built |
| Model invents facts | Reject rate by reason from the audit log | Planned (the log has the data; no report reads it) |
| Stale CRM fields | The date is carried in the facts; a flag for accounts not updated in N days | Date: Built. Flag: Planned |
| Rubric never worked, or drifts | Shadow log, and `check_promotion.py` on closed deals | Built |
| Rubric never worked, or drifts | Matching the shadow log to later outcomes | Planned (`check_promotion.py` reads the deal data, not the log) |
| Reviewers rubber-stamp | Approve rate and time to approve; second review of a sample of approved items | Planned (the audit log has timestamps) |
| Prompt change silently changes output | Version stored in each proposal; the evaluation set run before a change | Built (the run is manual) |
| Cost and latency at volume | Retry limit of one | Built |
| Cost and latency at volume | Count calls per day | Planned |
| Duplicate accounts | Duplicate proposal id refused | Built |
| Duplicate accounts | Check on account id and normalised name before queueing | Planned |
| Personal data in research | Brief schema has no contact fields; banned-content check on emails and phones | Built |

## 8. What was cut and why
- Letting the model set the score: not stable, not explainable.
- Autonomous CRM writes: no control point.
- Web scraping: legal and quality risk, and no network in this build.
- An agent framework: one fixed pipeline is easier to test and to explain.

## 9. How this maps into the CRM later
Account properties: account brief, review status, reviewed by, reviewed at. Fit tier, score and reasons are not written while the rubric is in shadow mode. A task for the reviewer is created when a proposal enters the queue (Planned; the review queue is a folder). The write to those properties happens only after approval. No CRM calls are made in this build; a local JSON file stands in.

## 10. Open decisions (owner to confirm)
0. **Shadow mode and the promotion bar (new).** The score is hidden until it passes the bar in section 3. Confirm the bar (the four conditions, the 95% level) and who the named sales leader is. Until then, no tier appears anywhere a rep can see.
1. Rubric attributes and their bands.
2. Tier cut-offs (currently quantile-based on training scores).
3. Which actions need approval (the draft-brief choice in section 6).
4. The model and provider, and the prompt wording.
5. Where the review queue lives (CRM tasks, a shared tool, or a table).
6. Whether an AE may approve their own account (the rule is Planned, not built).
7. **Where the approval boundary sits (new).** Today it is files plus a hashed audit line, which is a workflow control only. Decide whether the real approval lives in the CRM (permissions and field history) before any live write.

## 11. Amendment 2026-12-01: Live model run
Written before the live client code. It describes a run that has not happened. Until one has, README and the stand-in notes stay as they are: no live model has been run.

**What is sent.** Only the synthetic accounts in `eval/accounts.yaml` (23 accounts of the fictional company Nethbrook, with their field overrides), through the existing prompts (`prompts/system.txt`, `prompts/brief.txt`) and the existing facts block. No real data, no CRM export, no contact details. The shadow score and tier are not in the facts, as today. Provider: Anthropic, Sonnet class. The default model name is `claude-sonnet-5-5`, set in `live/live_config.yaml` and not in code. Model ID verified on 2026-12-01 against the Anthropic models overview page, which lists `claude-sonnet-5-5` as the Claude API ID for Claude Sonnet 5.5.

**What is measured.** For each brief: which of the existing automatic checks pass or fail (schema, facts only, limits, banned content, markup, language), how many attempts were needed, input and output tokens, and latency per call. The checks, their config and the red team set are unchanged. The live output goes through the same `generate_checked` and `run_checks` path as the stand-in output.

**What is not measured.** Whether a brief is good. Passing the checks says only that the brief has no crude failure those patterns can see. The seven red-team misses (reworded facts, plain-words news, a lowercase invented person, an indirect competitor claim, empty filler, unsupported praise, a contradiction) pass by design. Judging a brief needs a person reading it against the `brief_must` and `brief_must_not` notes. There is no model-graded quality score, and none is added.

**Shadow mode is unchanged.** The fit score stays hidden. The live run neither shows it nor changes it. It writes nothing to any CRM and nothing to the review queue, the audit log or the CRM stand-in. Its only output is the results folder described below.

**Limits.**
- Call cap: 46 requests per run (23 accounts times two attempts, the first try plus the one allowed retry). Every request counts, including a retry after a transient error. When the cap is reached the run stops and is marked incomplete.
- Max output tokens: 3000 per call. The model may think before it writes, and thinking tokens count against this limit, so the value leaves room for it. A reply cut off by the limit is recorded and goes through the checks as it is.
- Timeout: 60 seconds per request.
- One retry on a transient error (HTTP 429, HTTP 5xx, a timeout or a connection error), after a 5 second wait. A second transient error on the same request is recorded and ends that attempt. The SDK's own automatic retries are switched off, so the count above is the true count.
- Stop on the first authentication or permission error (HTTP 401 or 403). The run ends at once, with no further requests. Any other non-transient error (for example HTTP 400 or 404) also stops the run, because it would repeat for every account. Only transient errors are retried.
- Upper bound per run: about 212,000 tokens (46 calls, at most 1,600 input and 3,000 output tokens each; the longest rendered prompt is about 4,000 characters). At the list prices on the models overview page ($2 per million input tokens, $10 per million output tokens) that is under $2. A normal run uses far less: 23 calls, and a brief is a few hundred output tokens.

**Key handling.** The key is read only from the environment variable `ANTHROPIC_API_KEY`. It is never printed, never logged, never written to a file, and request headers are never logged. Error text is scrubbed of the key value before it is stored. If the variable is missing or empty, the script prints "ANTHROPIC_API_KEY is not set, nothing was run" and exits 0 without contacting anything. The script also does nothing unless `live/run_request.yaml` says `run: true`.

**Where results go and what is in them.** `live/results/`, committed back to the branch by the workflow:
- `briefs/<nn>_<account_id>.txt`: the final brief as plain text, with the attempt count. The number keeps the 23 entries apart, because some account ids appear twice in the eval set (field overrides).
- `check_outcomes.csv`: one row per account with the category, attempts, pass or fail, the names of the failing checks and the failure details, input and output tokens, and latency.
- `calls.csv`: one row per request with account, attempt, tokens, latency, stop reason and error class.
- `LIVE_RUN.md`: exact counts, the model name, the date, total input and output tokens, whether the run completed, and the failure criteria below applied to the numbers. It contains no statement about brief quality.

**What counts as a failure of the live run.** Written before the run. These judge the run and the pipeline fit, not the briefs.
1. The run did not complete: it stopped on an authentication or model-not-found error, reached the call cap, or did not give all 23 accounts a final brief.
2. More than 3 of the 23 final outputs fail the schema check (not a JSON object, missing keys, wrong types). That points to a prompt or parsing problem, not a bad brief.
3. Among the 20 accounts that are not hostile-field cases, more than 6 final briefs fail any automatic check (fewer than 14 of 20 pass). The stand-in passes all 20. The threshold was chosen before the run and is not derived from data.
4. More than 2 calls stop because of the output limit, or the mean output tokens per call exceed 2000. Either would mean the limit is wrong for this task.
5. The results files are missing or the key value appears in any of them.

Not failures: retries, individual check failures below the thresholds, and the three hostile-field accounts passing or failing. Their result is reported, and no pass or fail is expected for them from a live model. A run with none of the five failures is not evidence that the briefs are good.

**After the run.** The README status lines change only after a run has produced results, and only to what the results say. Reading the briefs is a separate step done by a person.
