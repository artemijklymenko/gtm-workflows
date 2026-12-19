# AI account scoring

*AI account research and fit scoring, with a human approval step*

**From my work.** I have built ICP fit scoring and a research brief per account with Clay and Apollo, calling the Claude and OpenAI APIs, and worked with marketing on lead scoring.

## What this does for a revenue team

In the design, simple rules score how well a new account fits, and a short brief is written for the first meeting from the account facts. Automatic checks run on every brief, and nothing is written to the CRM until a person approves it. In this repository the briefs come from an offline template, the CRM is a file that stands in for one, and no live model has run.

## In short

- Rule: a rubric of rules scores account fit, and the score runs in shadow mode (computed and logged, shown to nobody). Every brief is held for a person to approve, edit or reject, and a failing brief cannot be approved until it passes.
- Boundary: nothing is written to the CRM without approval. The approval gate is a workflow control, not a security boundary.
- Decision for a team: confirm the bar that would let the fit score be shown (a 95% lower bound of the AUC above 0.5, a positive tier A minus C gap, a win over the segment-only baseline, and a named sales leader's sign-off), and where approval really lives.
- Result on the synthetic data: the fit score comes from a rules baseline and missed its promotion bar. Its AUC on later deals was 0.45, where 0.50 is chance, so it is shown to nobody. Briefs come from an offline stand-in and no live model has run.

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

A failing brief is never dropped or fixed silently. It goes to the queue with the failures shown.

## What it found

- On later deals the top tier won 15.0% (9 of 60) and the bottom tier 17.6% (15 of 85). The interval for the gap (-14.7 to +10.2 points) includes no difference, so the test is inconclusive and the best estimate is unfavourable.
- A segment-only rule scored AUC 0.59 against 0.45 for the rubric. It is not validated either: it rests on one segment and was picked after the first result was seen.
- The promotion check fails 4 of 5 conditions on the current later deals.
- The red team set has 29 bad briefs. Before the fixes the checks caught 12, crashed on 1 and passed 16. Now they catch 22 and miss 7, and the misses cannot be caught by patterns.
- One file edit could change an approved proposal, with four more holes alongside it. The writer now checks a hash of the approved content and the reviewer list itself.
- A test that could not fail (it ended in `or True`) was found by re-reading the code.

## Limits

- The fit score is not validated. It runs in shadow mode, and no reviewer, brief, prompt or CRM field shows it.
- No live model has been run. The live run has not been made yet, so brief quality is unknown. A live client is built and switched off.
- Data is synthetic (a fictional company, Nethbrook). The build claims no real-world result.
- The automatic checks catch crude failures only. The person who approves is the real control.
- Two design changes made after an independent review are open decisions: keeping the score hidden until it passes the bar, and where the approval boundary sits.
- The audit log is append-only by convention only. Anyone with write access to the folders can forge an approved file and a matching audit line.

## In a real stack

Account facts would come from the CRM (HubSpot or Salesforce) and an enrichment provider (Apollo, Clay or ZoomInfo), the brief would be drafted by a model step (Claude or OpenAI API), and approval would be recorded by the CRM itself with field history, not by files. The fit score and its shadow log would sit alongside it in the CRM. Revenue operations would own the rubric and the checks, with a named sales leader signing off any score before it is shown.

## Run it

```
python agents/ai-account-scoring/run_demo.py
python -m pytest agents/ai-account-scoring -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/RUBRIC_REPORT.md](reports/RUBRIC_REPORT.md), [reports/PROMOTION_CHECK.txt](reports/PROMOTION_CHECK.txt)
