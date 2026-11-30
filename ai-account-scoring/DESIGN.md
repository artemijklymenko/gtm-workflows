# Design: AI account research and fit scoring, with a human approval step

Written before any code. Section 10 lists what is waiting for a decision.

## 1. The problem in three lines
- A new account appears (inbound lead or SDR target). Sales needs to know how good a fit it is and needs a short brief before the first meeting.
- Doing this by hand is slow and uneven. Handing it to a language model with no controls puts invented facts and unexplained scores into the CRM.
- This build does both jobs and puts a person between the AI and the CRM. Nothing is written until a human approves it.

## 2. The workflow
```mermaid
flowchart TD
  A[New account] --> B[Gather facts: CRM fields now; enrichment and public research in a real deployment]
  B --> C[Rules-based fit score with reasons, from rubric file]
  C --> D[Model writes the brief from those facts only]
  D --> E{Automatic checks on model output}
  E -- fail --> D2[Retry once] --> E2{Checks again}
  E2 -- fail --> F
  E -- pass --> F[Review queue, failures shown to reviewer]
  E2 -- pass --> F
  F --> G{Person: approve, edit or reject}
  G -- approve or edit --> H[Write to CRM]
  G -- reject --> I[Nothing written]
  H --> J[Audit log]
  I --> J
  J --> K[Edits and rejections reviewed: rubric and prompt updated]
```

## 3. The key decision: who decides the score
**Chosen: the fit score comes from transparent rules in a config file. The model writes the brief and explains. It does not set the number.**

The score drives routing and prioritisation. So it must be:
- the same on Monday and Tuesday for the same account (a model can answer differently on each run);
- explainable to a rep in one sentence ("Tier A: 300 field workers, 12 sites, uses spreadsheets");
- auditable: a person can open one file and see every weight, and see who changed it.

What is lost: a model can read unstructured signals that rules cannot (a news item, a job post, a tone in an email). How it is recovered: the model may propose a "signal to consider" in the brief. A human can accept it, which means editing the rubric or the account note. It never changes a score silently.

## 4. The fit rubric
- **Attributes:** field workers, number of sites, field-worker share of headcount, current tooling, hiring field staff, and company size within its segment. Source and country are left out (source is a deal property, not an account fact; country is a weak, many-valued field for a few hundred deals).
- **Weights from history:** from closed deals, for each attribute value, compare actual wins with the wins expected from that deal's segment base rate. Points come from the log of (wins + prior) / (expected + prior). Within-segment comparison means the rubric can only score a value up if accounts with it beat other accounts in the same segment.
- **Training history:** new-business deals created in the data window and already closed. Open deals, expansions and pre-window deals are excluded (pre-window history is survivorship-biased: early losses are missing).
- **Small-sample guard:** a value with fewer than the minimum number of deals gets zero points and is marked "not enough data". Points are shrunk toward zero by the prior and capped.
- **Tiers:** score starts at 0, points add up. A, B and C use cut-offs written into the rubric file. They come from score quantiles on the training deals and are reviewed by a person.
- **Not re-learning segment:** the expected-wins step removes segment. The report also compares the rubric with a segment-only baseline. If the rubric does not beat it, the report says so.
- The scorer reads `rubric/rubric.yaml`. It does not re-derive on every run.

## 5. Controls on the model output
- Structured output with a schema (fixed fields, fixed types).
- Facts-only check: every number and every capitalised name in the brief must appear in the input facts. Anything else fails.
- Length and tone limits (word counts, no hype words, no exclamation marks).
- Banned content: invented contacts (emails, phone numbers, people), invented news, competitor claims, claims about revenue or funding that are not in the facts.
- On failure: retry once. If it fails again, the proposal still goes to the review queue with the failures shown. A failing brief is never silently dropped or silently fixed.

## 6. The approval step
- Reviewer sees: score, tier, reasons, brief, check results, and the exact fields that would be written.
- Actions: approve, edit (then approve), reject with a reason. Every action needs a reviewer name.
- Who can approve: a list of named reviewers in config (RevOps, sales managers). The AE who owns the account cannot approve their own proposal in a real deployment (see section 10).
- Needs approval: writing a tier or score (changes routing). Writing the brief to the CRM record. Does not need approval: saving a draft brief in the review queue, which only the reviewer and AE see. This is a design choice: a draft changes nothing downstream.
- Audit record: one append-only line per action with time, reviewer, proposal id, action, reason.

## 7. What breaks first and how it would be found
| Risk | How it would be found |
|---|---|
| Model invents facts | Facts-only check; reject rate by reason in the audit log |
| Stale CRM fields | A "facts as of" date in every brief; flag accounts not updated in N days |
| Rubric drifts as the market changes | Re-run the time-split evaluation each quarter; watch tier A win rate |
| Reviewers rubber-stamp | Track approve rate and time to approve; sample approved items for a second review |
| Prompt change silently changes output | Prompt files are versioned; version stored in each proposal; run the eval set before a change |
| Cost and latency at volume | Count calls per day; retry limit of one; queue is asynchronous |
| Duplicate accounts | Check on account id and normalised name before queueing |
| Personal data in research | Brief schema has no personal-contact fields; banned-content check on emails and phones |

## 8. What was cut and why
- Letting the model set the score: not stable, not explainable.
- Autonomous CRM writes: no control point.
- Web scraping: legal and quality risk, and no network in this build.
- An agent framework: one fixed pipeline is easier to test and to explain.

## 9. How this maps into the CRM later
Account properties: fit tier, fit score, fit reasons, account brief, review status, reviewed by, reviewed at. A task for the reviewer is created when a proposal enters the queue. The write to those properties happens only after approval. No CRM calls are made in this build; a local JSON file stands in.

## 10. Decisions for Artem to confirm
1. Rubric attributes and their bands.
2. Tier cut-offs (currently quantile-based on training scores).
3. Which actions need approval (the draft-brief choice in section 6).
4. The model and provider, and the prompt wording.
5. Where the review queue lives (CRM tasks, a shared tool, or a table).
6. Whether an AE may approve their own account.
