# Knowledge assistant

*Product answers that show their source, and a weekly note on what shipped*

**From my work.** I turned a request for a product FAQ bot into a company-wide knowledge assistant and an internal sales newsletter on new products and how to sell them.

## What this does for a revenue team

Customer success and sales ask product questions in chat, and the same few people answer. Answers sit in documents nobody can find, and old limits keep circulating. This build answers only from the current documents, puts a source on every sentence, and says "not in the documents" when they do not cover it. Declined questions become a list of what to write next. Each week it drafts a note on what shipped and which open deals it matters to, and an editor approves it before sales sees it.

## In short

- Rule: answers come only from current documents, every sentence carries a source, and seven checks run on each answer. A question the documents do not cover is declined and filed as a gap. A weekly note on what shipped waits for an editor to approve it.
- Boundary: the document's effective date decides what is current. The pass bar is zero sentences outside the labelled support, a 0.90 decline rate and every changed limit correct. A note lists 3 deals per change and 4 customers, and a proposal waits 7 days.
- Decision for a team: who the editor is, whether a pricing answer may be shown without a person, and whether a note may go out unedited.
- Result on the synthetic data: the baseline passed 61 of 92 eval cases against a bar of 85 percent (35 of 80 answer cases on the strict reading) and failed. No live model run has been recorded: every score comes from a rules baseline.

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

## What it found

- On the strict reading, where every sentence must cite labelled support, the baseline passed 35 of 80 answer cases. On the looser pass rule it passed 51 of 80 answer cases and 10 of 12 note cases, 61 of 92 in all, against a bar of 85 percent. Neither meets the bar, and the looser rule was adopted after the first scores were read.
- Retrieval put a supporting passage in the top 5 for 60 of 60 answerable cases, but that is easy by construction. On 13 answerable questions worded differently it was 5 of 13 in the top 5, and the baseline passed 3 of 14 paraphrased cases.
- It does well on simple lookups (13 of 17) and badly on the traps: several passages 3 of 10, apparent conflicts 3 of 6, must decline 9 of 15.
- Sentences citing a passage outside the case's labelled support: 69 against a bar of zero.
- On the 300 chat questions it answered 238 and declined 62, 50 of them filed as 45 documentation gaps. Without superseded handling the changed-limit cases pass 2 of 12, with it 9 of 12.
- The step to cut is the standalone citation-format check: on 402 corrupted copies of good answers it caught 0 faults that no other check caught.

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result.
- No live model run has been recorded. The baseline scores are not model scores. The live run is wired in `live/` and has not been run.
- The graders match text, so a model that words an answer differently could fail a case it got right.
- The 80 answer cases reuse the documents' wording and share their writer's blind spots. The 14 paraphrased cases are too few to give more than a direction.
- Matching uses segment, tier and requests only, so the same large open deals recur under several changes.
- Approvals are a file-based demonstration run by a scripted editor. A real send needs the mail or chat system and a person.

## In a real stack

The documents would live in a documentation library, questions would arrive in Slack, and open deals and customers would come from the CRM (HubSpot or Salesforce). The weekly note would reach sales by email after an editor approves it. The docs owner would keep the library current, with revenue operations owning the checks and the pass bar and an editor owning the note.

## Run it

```bash
python agents/knowledge-assistant/run.py
python -m pytest agents/knowledge-assistant -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/EVALS.md](reports/EVALS.md), [reports/DOC_GAPS.md](reports/DOC_GAPS.md)
