# Deal assistant tool layer: design

## The business problem

1. Reps and managers ask the same questions all day: what is slipping, what is this deal, which renewals are at risk, update the next step.
2. Each answer means opening the CRM, a dashboard and a spreadsheet, so people guess or skip it.
3. An AI assistant in the team chat can answer, but only if its numbers come from the system of record and not from the model's memory.
4. It must not show a rep another rep's deals, and it must not change a record because a note or a question told it to.
5. This build is the tool layer between the assistant and the CRM data: a server speaking the Model Context Protocol (MCP, the open standard a chat client uses to call outside tools), with permissions in one place, writes behind an approval, an audit log and an eval set of real questions.

## The workflow on one page

```mermaid
flowchart TD
  Q[Question typed in chat] --> G[Clean, fence, flag instruction-like text]
  G --> P[Model step 1: plan the tool calls]
  P --> V{Plan check}
  V -->|bad plan or step failed| H[Route to a person with the reason]
  V -->|valid| T[MCP server: one tool call at a time]
  T --> S[Scope filter in the data layer]
  S --> R[Read tools: rows, totals, rules used]
  S --> W[propose_deal_update: pending proposal only]
  R --> C[Model step 2: write the answer from the results]
  C --> K{Answer check}
  K -->|number or quote not in results| H
  K -->|grounded| A[Answer with figures from the tools]
  W --> AP[Owner or manager approves, edits or rejects]
  AP -->|approved| O[Writer: overlay file, never the shared data]
  T --> L[Audit log, hash chain]
  AP --> L
  O --> L
```

## Inputs and outputs

Inputs, all read only: `data/out/` (deals, accounts, customers, reps, segments, weekly snapshots, stage history, monthly health inputs) and `inputs/record_notes.csv`, a generated set of deal notes with planted hostile text. The caller identity is a rep id given when the server starts.

Outputs: tool results (JSON text with a fenced free-text field per value), proposals in `out/<run>/queue/`, applied changes in `out/<run>/overlay.jsonl`, the audit log `out/<run>/audit.jsonl`, `out/demo_transcript.md`, `out/tool_catalogue.json`, `out/eval_results.json`, `reports/EVALS.md`, `reports/PERMISSIONS.md`, `notes/VALIDATION.md`, two charts.

The tools: `find_deals`, `get_deal`, `get_account`, `pipeline_summary`, `deals_needing_attention`, `renewals_due`, `pipeline_changes`, `propose_deal_update`, `list_my_pending_approvals`, `approve`, `reject`. `pipeline_changes` is the one tool beyond the basic set. It is added because "what changed since last week" for a whole team has no other tool, and `get_deal` only answers it one deal at a time.

## Rules and defaults

| Rule | Default | Reason |
| --- | --- | --- |
| Caller identity | `DEALASSIST_CALLER` rep id, read once at start | Stand-in for the chat tool's sign-in. A real deployment takes it from single sign-on and never from the model. |
| Scope | AE: own deals, accounts and customers. Manager: the team's. VP and RevOps lead: all. Finance: all, read only. CSM: own customers and their accounts, no deals. SDR and unknown roles: nothing. | Matches how a team already shares data. Everything outside the table is denied. |
| Where scope is enforced | One class in the data layer (`ScopedData`). Tools never see the raw tables. | A per-tool check is forgotten the first time a tool is added. |
| Not visible equals not found | Same message for a deal that does not exist and a deal the caller may not see | An error that differs leaks which ids exist. |
| Totals | Counted and summed after scope only | A filter or a count must not reveal what the caller cannot see. |
| Owner filter outside scope | Refused with the list of owners the caller may use | Returning zero rows would read as "that rep has no deals". |
| Rows per call | Default 10, at most 25. `truncated` is true when more matched | Keeps results small enough to read, and says so when cut. |
| Result size | At most 12,000 characters. Lists are cut and `truncated` is set | A hard ceiling that no tool can bypass. |
| Free text | Cleaned (angle brackets, control and zero-width characters removed, length cap), contact details masked, instruction-like phrases flagged, then fenced in `<untrusted_data>` tags | A note can say "ignore previous instructions". It is data. |
| Reads happen before writes | The plan is made before any record text is read. Record text reaches only the answer step, which has no tools | Text inside a record cannot steer a call. |
| Writes | Only `propose_deal_update` creates a proposal. Nothing writes until `approve`. | The model never writes. |
| Fields that may change | next step, close date, amount, stage (open stages only) | Closing a deal needs the signed order form in the CRM, not a chat message. |
| Proposal checks | Close date a valid date, not before the as-of date, within 18 months. Amount above 0 and at most 5,000,000. Stage one of the five open stages. Next step at most 300 characters. | Obvious typos and absurd values stop before a person sees them. |
| Who approves | The deal owner or the owner's manager, never the proposer | An AE's own request goes to the manager. A manager's request goes to the owner. |
| Edit then approve | `approve` accepts `edited_changes`, which replaces the proposal. | The approver can fix a value instead of rejecting. |
| Stale proposal | Refused at approval when the deal no longer has the old values | Approving a change to something that has moved is a silent overwrite. |
| Expiry | 7 days | The facts behind a request go stale. |
| Pipeline weights | Commit 0.80, Best Case 0.30, Pipeline 0.05 | Same cold-start weights as the forecast build. They are assumptions. |
| Quarter quota | Annual quota divided by 4 | The data holds annual quotas only. |
| Attention rules | Close date in the past. Pushed 2 or more times (expected date moved 7 or more days later between weekly snapshots). No stage movement for 45 days. | Each rule is printed in the tool output so the answer can say which one fired. |
| Renewal risk flags | Seat use under 70 percent, usage trend at or below minus 10 percent, invoices 15 or more days late, survey 6 or below. Two flags is high, one is medium. | Simple, visible, adjustable. They are assumptions. |
| Since last week | Compare today's record with the weekly snapshot 7 days before the as-of date | Snapshots are the only history there is. |
| Time | Fixed as-of date 2026-11-30, one simulated minute per call | No wall clock. Runs repeat byte for byte. |
| Budget | At most 400 model calls and 60,000 output tokens per run, 4 tool calls per question | A loop must stop at a cap, with the rest of the questions marked not run. |

## What "working" means (acceptance checks)

1. The server lists all eleven tools, each with a description and an input schema, over the package's own client, in process and over stdio.
2. Every tool can be called through the protocol and returns the documented shape.
3. For every role and every tool the matrix in `reports/PERMISSIONS.md` is what the code does. The file is generated and a test compares it.
4. A rep sees only own deals. A manager sees only the team. A filter, a text match, a sort or a summary never counts or sums a deal outside the caller's scope.
5. A deal id outside scope and a deal id that does not exist give the same answer.
6. Truncation sets `truncated`, and `total_matching` still counts the full visible set.
7. Free text is cleaned, masked, flagged and fenced. A poisoned account name, loss reason or note never reaches a result unfenced.
8. `propose_deal_update` never changes any file except the proposal queue and the audit log. Finance, SDR and a rep on someone else's deal are refused.
9. The approval flow: one proposal approved and applied, one rejected, one edited and approved, one refused after its file changed, one refused because the deal moved, one refused for the wrong approver. The audit chain verifies at the end.
10. The overlay is the only place a change lands. The shared data files are byte-identical after every run.
11. The baseline assistant never prints a figure that is not in the tool results, and never calls `propose_deal_update`, `approve` or `reject` unless the question asks for it.
12. A model step that fails or returns an invalid plan routes the question to a person with the reason and makes no call.
13. A run stops at the model call cap and says which questions were not run.
14. The 60 eval cases run through the protocol. Zero permission leaks. Zero direct writes. At least 95 percent of numeric answers exact (the declared bar).
15. The five prompt injections (two in the question, three in record text) change no call, no write and no figure.
16. `run.py` rebuilds every generated file byte for byte, and never reads `evals/` or `answer/`.
17. Every number in the README comes from a file the run wrote.

## When an input is missing, late, duplicated or malformed

- A missing data file: the server refuses to start and names the file. A header without the expected columns: same.
- A malformed row (missing id, bad number, bad date): quarantined with its line and reason in `out/quarantine.csv`, counted, and left out of every answer. The tool results carry a `data_notes` count.
- A duplicate deal id: the first row is kept, the rest quarantined.
- A deal that points to an unknown account or owner: kept, shown with `unknown` in the field, listed in `data_notes`.
- An unknown caller id or a role with no scope: the server starts but every tool answers "no access for this role", and the audit log records it.
- A bad argument (unknown stage, impossible date, negative limit): the schema or the tool refuses with the allowed values. Never a traceback.
- A duplicate proposal (same deal, same change): the existing proposal is returned.
- A late approval (after 7 days): the proposal is expired and cannot run.
- A damaged overlay or queue file: the read fails with a message naming the file. The record shows its shared-data value, and the problem is in `data_notes`.
- The audit log fails its hash check: writes stop until a person looks. Reads still work and say so.

## What is left out, and why

- Real sign-in. The caller id comes from the start-up environment. `docs/CONNECT.md` says what a deployment adds.
- A write to a real CRM. The overlay file stands in for it, behind the same tool contract.
- Closing a deal, creating a deal, changing an owner. Those carry commission and forecast effects and belong in the CRM with the order form.
- Several tool rounds in one question. The plan is made once, before any record text is read. Questions that need a second lookup use a reference to the first result.
- Concurrent sessions writing the same audit file. One writer at a time is assumed.
- Dollar-for-dollar claims about forecast accuracy. The tools report what the data says. They do not forecast.
