# Design: AI account research and fit scoring, with a human approval step

First written before any code, then revised after an independent review (see CHANGELOG.md). Items not yet built are marked Planned. Section 10 lists what is waiting for a decision.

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
