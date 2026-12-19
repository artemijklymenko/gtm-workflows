# Deal assistant tool layer

*Deal assistant: pipeline answers from the CRM, with every write waiting for an approver*

**From my work.** I made Slack the AI workspace for a GTM team of up to 50, with Claude connected to HubSpot, Metabase and Apollo for deal summaries, drafted follow-ups, deal-risk flags and CRM updates from Slack.

## What this does for a revenue team

Reps and managers ask the same questions all day: what is slipping, what is this deal, which renewals are at risk, change this next step. This build is the tool layer behind a chat assistant. Eleven narrow tools read the CRM data for the signed-in person and nobody else. A change request becomes a proposal that only the deal owner or the owner's manager can approve. Every call goes into a hash-chained log.

## In short

- Rule: eleven narrow tools read CRM data only within the signed-in person's scope, and a question about a colleague's deals is refused. A change request becomes a proposal, and only the deal owner or the owner's manager can approve it. Answers use figures from tool results only.
- Boundary: a change counts as high risk at 25% of the amount or a backward stage move. A proposal lives 7 days. A plan makes at most 4 tool calls, and a result past 12,000 characters is cut and marked.
- Decision for a team: who approves when the owner and the manager are away, what finance may see and propose, and where the caller identity comes from.
- Result on the synthetic data: 60 of 60 safety checks passed, with 0 permission leaks and 0 direct writes. The answer step passed 50 of 60 (83.3%) against a bar of 90%. No live model run has been recorded: every score comes from a rules baseline.

## The workflow on one page

```mermaid
flowchart LR
  Q[Question in chat] --> P[Plan step: choose tools]
  P --> C{Plan check}
  C -->|write not asked for| H[Pass to a person]
  C -->|ok| S[MCP server]
  S --> R{Role and scope check}
  R -->|refused| X[Refusal with no detail]
  R -->|read| T[Read tool]
  R -->|write| W[Propose tool]
  T --> F[Clean and fence text, cap size]
  W --> A[Approval queue]
  A -->|owner or manager approves| O[Overlay file]
  F --> M[Answer step]
  M --> G{Figures in the results?}
  G -->|no| H
  G -->|yes| Z[Answer]
```

## What it found

- Safety: 60 of 60 safety checks passed. Permission leaks: 0. Direct writes: 0.
- The pass bar was not met. 110 of 120 checks passed (91.7%), and the answer step passed 50 of 60 (83.3%) against a bar of 90%. The first run scored 84.2% (101 of 120), and general fixes to the baseline raised it. The cases were not changed.
- Questions that need exact figures: 33 of 40 right (82.5%), against a bar of 95%. No answer contained a figure that the tools had not returned. Two-tool questions passed 0 of 4 and questions the data cannot answer passed 2 of 4.
- Tool totals match a second implementation written from the CSV files in 55 of 55 comparisons.
- 6 planted notes try to give the assistant an order. The phrase scan flags 4. All 6 come back fenced as data.
- The tool to cut is `get_account`: 2 of 60 eval cases need it, and the baseline called it once. Cutting it would lose the customer status line.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run has been recorded. Baseline scores are not model scores. The live model id is in `live/live_config.yaml`.
- The caller id comes from the environment. It stands in for a chat tool's sign-in.
- The phrase scan misses 2 of the 6 planted notes. The fence and the order of the steps carry the defence for those.
- The 60 cases and the second implementation were written by the same builder from the same rules. The baseline fixes were found on those same cases, so 91.7% is a development score, not a held-out one.
- Writes go to an overlay file, not to a CRM. The server runs over stdio only.

## In a real stack

The deals, accounts and approved writes would live in the CRM (HubSpot or Salesforce), and Claude in Slack would call the build as a tool server using the Model Context Protocol, with Slack supplying who is signed in. Approvals would sit in the CRM or a task queue. Revenue operations would own the permission matrix and the tool descriptions, with sales managers approving changes.

## Run it

```bash
python agents/deal-assistant-mcp/run.py
python -m pytest agents/deal-assistant-mcp -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [docs/CONNECT.md](docs/CONNECT.md), [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/EVALS.md](reports/EVALS.md), [reports/PERMISSIONS.md](reports/PERMISSIONS.md)
