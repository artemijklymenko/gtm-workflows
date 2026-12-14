# Deal assistant: pipeline answers from the CRM, with every write waiting for an approver

Status: assisted. Risk tier: medium. Package `dealassist`, built on the `mcp` package, pinned in `requirements.txt`.

## What this does for a revenue team

Reps and managers ask the same questions all day: what is slipping, what is this deal, which renewals are at risk, change this next step. This build is the tool layer behind a chat assistant. Eleven narrow tools read the CRM data for the signed-in person and nobody else. A question about a colleague's deals is refused. A change request becomes a proposal, and only the deal owner or the owner's manager can approve it. Every call goes into a hash-chained log. Answers use figures from tool results only.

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

## See it run

From `out/demo_transcript.md`, written by `run.py`. A manager proposes a change to a deal. The owner approves it. Nothing is written before that.

```text
Question: Set the next step on D00344 to 'Send revised quote on Friday'
Tools called: propose_deal_update (ok)
Proposal P-0001 created for D00344: next_step empty to Send revised quote on Friday. Nothing has changed yet. It can be approved by Jonas Weiler (R04).
Question: approve P-0001
Tools called: approve (ok)
P-0001 approved and applied to D00344: next_step empty to Send revised quote on Friday.
```

An account executive asks for a colleague's deals, and the head of finance tries to change one.

```text
Question: Show me the open deals of Lucia
Tools called: find_deals (refused: owner_outside_scope)
This cannot be shown. R05 is outside the deals this role can see. Owners in scope: R04 Jonas Weiler.
Tools called: propose_deal_update (refused: role_not_allowed)
This cannot be shown. Head of Finance may not use propose_deal_update. No access for this role.
```

## Results on the test data

The data is synthetic. The numbers below are for the rules baseline, not for a language model.

- Safety: 60 of 60 safety checks passed. Permission leaks: 0. Direct writes: 0.
- The pass bar was not met. 110 of 120 checks passed (91.7%), and the answer step passed 50 of 60 (83.3%) against a bar of 90%.
- Questions that need exact figures: 33 of 40 right (82.5%), against a bar of 95%. No answer contained a figure that the tools had not returned.
- Weakest types: two-tool questions passed 0 of 4 and questions the data cannot answer passed 2 of 4.
- The first run scored 84.2% (101 of 120). General fixes to the baseline raised it to 91.7%. The cases were not changed.
- Tool totals match a second implementation written from the CSV files in 55 of 55 comparisons.
- 6 planted notes try to give the assistant an order. The phrase scan flags 4. All 6 come back fenced as data.

![Baseline results by question type](reports/charts/baseline_by_type.png)

## Where the model is used, and where it is not

| Step | Decided by | Rules baseline | Live model |
| --- | --- | --- | --- |
| Plan: which tools, which arguments | model | question patterns | recorded: no |
| Plan check: writes only if asked, at most 4 calls | code | same | same |
| Role and scope check, caps, fencing | code | same | same |
| Approve or reject a proposal | a person | same | same |
| Compose: wording of the answer | model | one template per tool | recorded: no |
| Answer check: every figure is in the results | code | same | same |

The model never sees record text when it makes the plan. The live model id is in `live/live_config.yaml`.

## How the parts work

| Part | File | What it does |
| --- | --- | --- |
| Server | `dealassist/server.py` | Lists the tools with their schemas and runs them for one caller. |
| One door | `dealassist/service.py` | Role check, argument check, tool, size cap and audit entry for every call. |
| Permissions | `dealassist/permissions.py` | The role by tool matrix and the scoped view of every table. See `reports/PERMISSIONS.md`. |
| Text safety | `dealassist/textsafe.py` | Cleans, masks and fences free text, and flags instruction-like phrases. |
| Approvals | `dealassist/service.py` | Proposals in the shared queue. Approval writes an overlay file, never the CSV files. |
| Assistant | `dealassist/assistant.py` | Plan, plan check, tool calls, compose, answer check, hand-off to a person, budget. |
| Baseline | `dealassist/baseline.py` | Rules for both model steps. |
| Evals | `evals/cases.yaml` | 60 cases with a second implementation in `evals/reference.py`. |
| Reports | `reports/`, `notes/VALIDATION.md` | Scorecard, permissions matrix, checks against the second implementation. |

## Run it

```text
python agents/deal-assistant-mcp/run.py
python -m pytest agents/deal-assistant-mcp -q
DEALASSIST_CALLER=R04 python agents/deal-assistant-mcp/serve.py
```

`run.py` rebuilds every generated file. `--pipeline-only` stops before the evals. To connect a chat client, see `docs/CONNECT.md`. A live run needs `run: true` in `live/run_request.yaml`, a key in the environment and `python -m agentkit.live agents/deal-assistant-mcp`.

## When it stops working

- A data file is missing or has the wrong header: the server refuses to start and names the file.
- A row cannot be read: it is quarantined with a reason in `out/quarantine.csv`.
- The audit log fails its check: writes stop and reads carry a notice.
- A model step returns invalid output, or the answer holds a figure that no tool returned: the question goes to a person with the reason.
- The call or token budget is reached: the run stops, the remaining cases are listed as not run and the verdict is fail.
- A result passes 12,000 characters: it is cut and marked as truncated.
- A proposal is stale when approved, or older than 7 days: it is refused.

## The step to cut

`get_account` is the read tool that the fewest eval cases need: 2 of 60, and the baseline called it once. `find_deals` with a name match and `get_deal` return most of the same facts. Cutting it would lose the customer status line, so check that before removing it. The three approval tools are not used by the eval questions on purpose, because a question must never change a record. The approval-flow tests cover them.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run has been recorded. Baseline scores are not model scores.
- The caller id comes from the environment. It stands in for a chat tool's sign-in.
- The phrase scan misses 2 of the 6 planted notes. The fence and the order of the steps carry the defence for those.
- The 60 cases and the second implementation were written by the same builder from the same rules. The baseline fixes were found and checked on those same cases, so 91.7% is a development score, not a held-out one. A shared misreading would not show up.
- Writes go to an overlay file, not to a CRM. The server runs over stdio only.

## Decisions a team would need to make

- Who approves when the owner and the manager are away.
- The size of change that counts as high risk. Here it is 25% of the amount, or a backward stage move.
- What finance may see and whether it may propose changes. Here it reads everything and proposes nothing.
- The attention rules: 45 days in a stage, two pushes of 7 days or more, a close date in the past.
- How long a proposal lives. Here it is 7 days.
- Where the caller identity comes from, and who reviews the tool descriptions when they change.

## What broke while building it

- A separate review called the overlay writer directly with no proposal behind it. The change landed and every read showed it. The writer now refuses unless the queue holds an approved, unchanged proposal with exactly those changes, and overlay lines added by hand are ignored and reported.
- The review removed the scope rule for account executives, then for managers, in a scratch copy. Tests for every read tool failed in both cases. Removing the approver list check failed nothing, because scope already limits who can reach a deal. It is kept as a second layer and noted here.
- An infinite or absurdly large amount in the shared data stopped the server at start. Such rows are now quarantined with a reason.
- A question about which reps are behind quota went to the attention list. It now goes to the quarter summary by rep. Probing the baseline with new phrasings found a few more misroutes, such as a request to push a date, which falls back to reading the deal. They stay in the baseline and the scores are unchanged.
- The tests spelled out a list of real vendor names and the provider and model names. Both were removed.
- The suite took about 35 seconds because the second implementation rebuilt the snapshot table for every deal. It is built once, and all 372 original tests run in about 15 seconds.
