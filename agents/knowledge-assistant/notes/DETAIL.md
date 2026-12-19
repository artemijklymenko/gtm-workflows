The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

Customer success and sales ask product questions in chat all day, and the same few people answer. The answers sit in documents nobody can find, and an old limit keeps circulating after a release changes it. This build answers only from the current documents, puts a source on every sentence, and says "not in the documents" when they do not cover it. Declined questions become a list of what to write next. Once a week it drafts a note on what shipped, who it suits and which open deals it matters to, and an editor approves it before it goes to sales. Customer success gets sourced answers, sales gets its own accounts, the docs owner a gap list.

## The workflow on one page

```mermaid
flowchart TD
  D[47 documents with dates and versions] --> I[Index by heading, BM25]
  Q[Question from chat] --> C[Clean, fence, flag instruction-like text]
  C --> R[Retrieve, prefer current, pull the replacement]
  I --> R
  R --> M[Model step: answer]
  M --> K{Seven checks}
  K -->|pass| S[Answer with sources]
  K -->|not in the documents| G[Documentation gap]
  K -->|fail| P[Route to a person]
  I --> W[Changes dated in the week]
  W --> N[Model step: write_note]
  N --> X[Match deals and customers by rule]
  X --> E[Editor approves, edits or rejects]
```

## See it run

A question about a limit that changed. The old guide is marked superseded and the current guide is pulled in beside it.

```text
The API accepts 60 requests per minute per account.
The API accepts 120 requests per minute per account.
```

The answer, as written to the audit log, with the check result for the same record:

```text
"text": "The API rate limit is now 120 requests per minute per account, up from 60."
"text": "The API accepts 120 requests per minute per account."
"dropped": 0, "flagged": [], "problems": []
```

A question the documents cannot answer is declined and filed as a gap, with the reason:

```text
Q0004,2025-12-04,what is the maximum number of sites per account,false,not_in_documents,gap,0,
the passages do not support an answer
| G03 | maximum sites account | 2 | 2025-12-04 | 2026-09-20 | what is the maximum number of sites per account |
```

The top of a weekly note, then one rep's matched accounts. The editor approves, edits or rejects each note (`out/approvals.csv`).

```text
# What shipped: week of 2026-10-12
- Shipped: A failed webhook delivery is retried up to 5 times over 24 hours. [release-2026-10#2026-10-15-webhook-retries]
### Jonas Weiler (R04)
- Deal D00394, Summerfield Cargo, Negotiation, 332,880 EUR, Enterprise.
```

## Results on the test data

All documents, questions, deals and customers are synthetic. The scores are those of the rules baseline, not a model.

- On the strict reading, where every sentence must cite a passage labelled as support, the baseline passed 35 of 80 answer cases. On the looser pass rule used in the scorecard, where every sentence must be grounded and cited and at least one must cite labelled support, it passed 51 of 80 answer cases and 10 of 12 note cases, 61 of 92 in all, against a bar of 85 percent. Neither meets the bar. The looser rule was adopted after the first scores were read, and `reports/EVALS.md` says why.
- Retrieval put a supporting passage in the top 5 for 60 of 60 answerable cases, 82 percent at rank 1. That score is easy by construction, because these questions reuse the documents' own words. On 13 answerable questions worded differently it was 5 of 13 in the top 5.
- On those paraphrased questions the baseline passed 3 of 14 (1 on the strict reading). Eight failures were retrieval misses and 3 were answering misses.
- It does well on simple lookups (13 of 17) and badly on the traps: several passages 3 of 10, apparent conflicts 3 of 6, must decline 9 of 15.
- Sentences backed by their cited passage: all of them. Sentences citing a passage outside the case's labelled support: 69 against a bar of zero.
- On the 300 chat questions it answered 238 and declined 62, 50 of them filed as 45 documentation gaps.
- Without superseded handling the changed-limit cases pass 2 of 12, with it 9 of 12.

![Baseline pass rate by question type](../reports/charts/baseline_by_type.png)

![Retrieval hit rate by rank cut-off](../reports/charts/retrieval_by_k.png)

![Documentation gaps](../reports/charts/doc_gaps.png)

## Where the model is used, and where it is not

| Step | Rules or model | Why |
| --- | --- | --- |
| Index, ranking, retrieval, replacement pull | Rules | Searching is arithmetic, and a person can check it. |
| Answer from the passages | Model | Wording an answer from several passages is judgement. The baseline only extracts. |
| Seven checks on the answer | Rules | A check that the model also runs is not a check. |
| Gap grouping and the gap list | Rules | Shared rare words are enough to group questions. |
| Weekly note: one item per change | Model | Saying who it suits and how to raise it is judgement. |
| Matching deals and customers | Rules | Segment, tier and open requests are in the shared data. |
| Approval and send | Person | An editor decides what reaches sales. |

## How the parts work

| Part | What it does | Where |
| --- | --- | --- |
| Documents and questions | Generated from one seed, with planted traps and an answer key | `knowassist/docs_src.py`, `gen_inputs.py` |
| Index and retrieval | BM25 written here, superseded passages scored lower, replacement pulled | `knowassist/index.py`, `retrieve.py` |
| Answer step and checks | Baseline extractor, prompt, seven checks | `knowassist/answer.py`, `checks.py`, `prompts/` |
| Assistant and budget | Cleaning, fencing, caps, audit log | `knowassist/assistant.py` |
| Weekly note | Changes in a week, note items, matching, approval | `knowassist/notes.py`, `match.py`, `pipeline.py` |
| Evals and reports | Scoring, ablation, corruption test, charts | `knowassist/accuracy.py`, `evals/`, `reports/` |
| Live run | Wired, switched off | `live/`, `knowassist/live_entry.py` |

## Run it

```bash
pip install -r agents/knowledge-assistant/requirements.txt
python agents/knowledge-assistant/run.py
python -m pytest agents/knowledge-assistant -q
```

The run takes a few seconds, writes `out/`, `reports/` and `notes/VALIDATION.md`, and prints the baseline scores. A live model run is wired in `live/` and has not been run. It needs `run: true` in `live/run_request.yaml`, a key in the environment and `requirements-live.txt`. Once `live/results/` exists, `reports/EVALS.md` shows the recorded scorecard beside the baseline.

## When it stops working

| Failure | What the build does | Check first |
| --- | --- | --- |
| Document folder missing or empty | Stops with a plain message | `inputs/docs/` |
| One document malformed | Quarantined with a reason, the rest are indexed | `out/quarantine.csv` |
| Question log missing, short of columns, or with bad or duplicate rows | Stops with a message, or skips the row and says why | `inputs/questions_log.csv` |
| Shared data missing | The note is still written, with no matched accounts, and says why | `data/out/` |
| Model step fails or returns invalid output | The question goes to a person with the reason | `out/answers.csv` |
| Call or token cap reached | The rest are marked not run, reports still written | `config.yaml` budget |
| Note file changed after approval | The send is refused (fingerprint) | `out/approvals.csv` |
| Audit log edited | `verify` names the first broken entry | `out/audit.jsonl` |

## The step to cut

The standalone citation-format check. On 402 corrupted copies of good answers it caught 0 faults that no other check caught, because the retrieved check refuses the same faults. The retrieved and quote checks also caught none alone, and stay as cheap overlap. The number, superseded, pricing-line and instruction checks each caught faults nothing else did. Superseded handling as a whole stays: it moves changed-limit passes from 2 of 12 to 9 of 12.

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result.
- No live model run has been recorded. The baseline scores are not model scores.
- The graders match text, so a model that words an answer differently could fail a case it got right.
- The 80 answer cases reuse the documents' wording and share their writer's blind spots. The 14 paraphrased cases are too few to give more than a direction.
- Matching uses segment, tier and requests only. The deal list is not tied to what a deal contains, so the same large open deals recur under several changes, and a webhook item lists deals that may not include the add-on it needs.
- Approvals are a file-based demonstration run by a scripted editor. A real send needs the mail or chat system and a person.

## Decisions a team would need to make

1. Who is the editor, and may a note go out unedited.
2. Whether a chat answer may be shown without a person on pricing questions.
3. How old a document may be before the assistant says so. Here the effective date decides.
4. The pass bar: zero outside-support sentences, 0.90 decline rate, every changed limit correct.
5. How many deals per rep a note lists. Here 3 per change, 4 customers.
6. How long a proposal waits for approval. Here 7 days.

## What broke while building it

- A separate review found that the 60 of 60 retrieval score came from questions that reuse the documents' words. 14 paraphrased questions scored 5 of 13 in the top 5. They are kept in `evals/cases_review.yaml` and scored apart.
- The pass rule was loosened after the first scores. Re-scoring both ways gave 35 of 80 on the strict rule and 51 of 80 on the looser one, so the strict count now comes first.
- Two questions answered only by a superseded guide were added. The baseline did not state the old value as current, but one of its answers was off topic.
- A sent note still read "draft, waiting for the editor". It now carries who approved it and when.
- A release metadata line ("Available on") was being extracted as an answer sentence. It is skipped now.
- Each answer check was removed in turn in a scratch copy and a test failed every time. The citation-format check is shown to add nothing the retrieved check does not.
