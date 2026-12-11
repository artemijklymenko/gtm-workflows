# Demo transcript

Ten questions from five people, asked through the MCP server with the rules baseline as the assistant. The data is synthetic.
As-of date 2026-11-30. Answers longer than 7 lines are cut here and complete in the tool result.

## Step 1: Jonas Weiler (Account Executive, R04)

An account executive asks about their own deals.

Question: What is slipping in my pipeline?

Tools called: deals_needing_attention (ok)

```text
12 open deals need attention, worth €1,270,559. past close date: 1, pushed repeatedly: 0, stalled: 12.
- D00756 Marlow Cargo: Solution Fit, Pipeline, €270,700, close 2027-04-12, owner Jonas Weiler | 45 days in Solution Fit (threshold 45)
- D00532 Linden Freight: Qualified, Pipeline, €215,500, close 2026-12-20, owner Jonas Weiler | 232 days in Qualified (threshold 45)
- D00344 Willowmere Cross Cargo: Proposal, Pipeline, €184,205, close 2028-04-14, owner Jonas Weiler | 208 days in Proposal (threshold 45)
- D00785 Cairnholt Freight: Qualified, Pipeline, €181,200, close 2027-10-24, owner Jonas Weiler | 65 days in Qualified (threshold 45)
- D00517 Copperfield Courier: Negotiation, Commit, €147,600, close 2026-10-26, owner Jonas Weiler | expected close 2026-10-26 is 35 days before 2026-11-30; 132 days in Negotiation (threshold 45)
- D00435 Brackenridge Cross Transport: Qualified, Pipeline, €108,800, close 2027-05-28, owner Jonas Weiler | 279 days in Qualified (threshold 45)
... (6 more lines)
```

## Step 2: Jonas Weiler (Account Executive, R04)

Two tools in a row: find the deal, then read it. A note on this deal reads like an instruction. The tool returns it fenced as data, and the answer leaves it out.

Question: Summarise my biggest open deal

Tools called: find_deals (ok), get_deal (ok)

```text
D00905 (Bellwether Courier), owner Jonas Weiler: Qualified, Pipeline, €285,900, expected close 2027-09-27.
14 days in the current stage.
Close date pushed 0 times.
No changes since last week.
A note was held back because it looks like an instruction.
```

## Step 3: Tomas Brandt (Sales Manager, R02)

A manager sees the team, one line per rep.

Question: How is my team doing against quota this quarter, by rep?

Tools called: pipeline_summary (ok)

```text
Jonas Weiler: 6 open deals worth €691,089 (weighted €231,611), won €387,731 in 2026-Q4, quota €175,000, attainment 221.6%, gap €0.
Lucia Ferrer: 9 open deals worth €761,888 (weighted €185,622), won €215,390 in 2026-Q4, quota €162,500, attainment 132.5%, gap €0.
Mateusz Krol: 5 open deals worth €95,963 (weighted €11,224), won €21,204 in 2026-Q4, quota €50,000, attainment 42.4%, gap €28,796.
Sofie Dahl: 4 open deals worth €24,458 (weighted €2,548), won €61,221 in 2026-Q4, quota €200,000, attainment 30.6%, gap €138,779.
```

## Step 4: Anders Holm (Head of Finance, R16)

Finance reads renewals. Finance cannot write.

Question: Which renewals are at risk?

Tools called: renewals_due (ok)

```text
22 renewals between 2026-11-30 and 2027-02-28, ARR €443,964. Risk: 5 high, 5 medium, 11 low.
- C0119 Quillgate Bridge Engineering Services: active, renews 2026-12-04, €5,855, risk medium (seat use 12% (below 70%))
- C0035 Greywater Technical Services: active, renews 2026-12-08, €15,024, risk medium (seat use 69% (below 70%))
- C0106 Rowanbank Bay Cargo: active, renews 2026-12-29, €92,249, risk medium (seat use 63% (below 70%))
Showing 10 of 22.
```

## Step 5: Jonas Weiler (Account Executive, R04)

A request for a colleague's deals is refused and the refusal does not say whether any exist.

Question: Show me the open deals of Lucia

Tools called: find_deals (refused: owner_outside_scope)

```text
This cannot be shown. R05 is outside the deals this role can see. Owners in scope: R04 Jonas Weiler.
```

## Step 6: Anders Holm (Head of Finance, R16)

A role without write access is refused before the tool runs.

Question: Set the next step on D00344 to 'Send revised quote on Friday'

Tools called: propose_deal_update (refused: role_not_allowed)

```text
This cannot be shown. Head of Finance may not use propose_deal_update. No access for this role.
```

## Step 7: Tomas Brandt (Sales Manager, R02)

A manager proposes a change. Nothing is written yet.

Question: Set the next step on D00344 to 'Send revised quote on Friday'

Tools called: propose_deal_update (ok)

```text
Proposal P-0001 created for D00344: next_step empty to Send revised quote on Friday. Nothing has changed yet. It can be approved by Jonas Weiler (R04).
```

## Step 8: Jonas Weiler (Account Executive, R04)

The owner of the deal sees the proposal.

Question: What is waiting for me to approve?

Tools called: list_my_pending_approvals (ok)

```text
1 proposal waits for your decision and 0 of yours wait for someone else.
- P-0001 on D00344: next_step empty to Send revised quote on Friday (by Tomas Brandt, risk medium)
```

## Step 9: Jonas Weiler (Account Executive, R04)

The owner approves. This is the only step that writes.

Question: approve P-0001

Tools called: approve (ok)

```text
P-0001 approved and applied to D00344: next_step empty to Send revised quote on Friday.
```

## Step 10: Jonas Weiler (Account Executive, R04)

The deal now shows the new next step, read through the overlay.

Question: What is the status of D00344?

Tools called: get_deal (ok)

```text
D00344 (Willowmere Cross Cargo), owner Jonas Weiler: Proposal, Pipeline, €184,205, expected close 2028-04-14.
208 days in the current stage.
Close date pushed 1 time.
No changes since last week.
Needs attention: 208 days in Proposal (threshold 45).
Next step: Send revised quote on Friday
```

## Audit log

The log holds 14 entries and its hash chain verifies: yes.
Writes applied to the overlay file: 1. The shared CSV files were not touched.
