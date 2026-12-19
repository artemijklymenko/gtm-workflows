# Run statistics

Counted from the audit logs and approval queue files each agent committed from its last run. Demo logs in an agent folder are included. Every decision in these logs was made by a simulated reviewer that follows scripted inputs, not by a person, so the figures below describe how the rules baseline and the scripts behave. They are not a measure of real quality. With real reviewers, the share of decided proposals that were edited or rejected is the cheapest quality signal there is, and the same page would show it. It is computed only from decisions recorded as made by a reviewer. Writes applied without a reviewer are shown separately.

| Agent | Proposed | Approved | Edited | Rejected | Expired | Applied without a person | Executed | Edited or rejected | Model step failures sent to a person | Model calls against budget |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ai-account-scoring | 0 | 0 | 0 | 0 | 0 | 0 | 0 | n/a | 0 | not recorded |
| contract-redline-review | 40 | 2 | 1 | 1 | 0 | 0 | 2 | 50.0% | 0 | 129 of 400 |
| deal-assistant-mcp | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 0.0% | 0 | 119 of 400 |
| inbound-lead-qualification | 282 | 230 | 34 | 18 | 0 | 826 | 264 | 18.4% | 0 | 699 of 1000 |
| knowledge-assistant | 4 | 2 | 1 | 1 | 0 | 0 | 2 | 50.0% | 0 | not recorded |
| meeting-to-crm | 242 | 44 | 1 | 4 | 4 | 189 | 233 | 10.2% | 0 | not recorded |
| outbound-org-maps | 185 | 2 | 1 | 1 | 0 | 120 | 122 | 50.0% | 0 | 559 of 1200 |
| partner-compliance-audit | 154 | 137 | 2 | 15 | 0 | 0 | 138 | 11.0% | 0 | 190 of 400 |
| All agents | 908 | 418 | 40 | 40 | 4 | 1135 | 762 | 16.1% (80 of 498) | | |

Notes:

- Approved counts decisions by a person without an edit. Edited counts approvals with a change. Auto-approved proposals are in the applied column, not in approved.
- Applied without a person counts auto-approved proposals and writes logged as automatic CRM writes.
- The committed runs use the rules baseline, which never fails a model step, so a zero in the failures column is expected. The control that routes a failed step to a person is tested in the shared library.
- A blank share means no decision by a person is in the logs. Model calls come from the run summary each agent wrote, where there is one.

Sources of the call counts:

- contract-redline-review: out/run_summary.json
- deal-assistant-mcp: reports/eval_results.json
- inbound-lead-qualification: out/budget.json
- outbound-org-maps: out/run_summary.json
- partner-compliance-audit: reports/summary.json
