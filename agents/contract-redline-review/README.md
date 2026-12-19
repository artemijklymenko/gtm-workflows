# Contract redline review

*Contract redline review: which customer changes need Legal, and which do not*

**From my work.** I have redlined customer contracts myself before passing them to Legal, and later used a retrieval-based agent that reviewed customer documentation for redlines, which changed how contracts were negotiated.

## What this does for a revenue team

A customer returns the standard agreement with edits. The deal owner cannot tell a routine edit from a serious one, so everything waits in Legal's queue. This build compares each returned contract with the standard template and a written playbook. It sets cosmetic edits aside and sorts each real change into routine, pre-approved fallback, or needs a named approver. The deal owner gets a one-page review per deal. The build writes no contract language of its own.

## In short

- Rule: each returned contract is compared with the template and the playbook. The stricter of the rules and the model wins, and suggested replies are playbook wording only.
- Boundary: a figure settles a sentence only when the figure is all that changed. Any other new or removed word sends the change to Legal. A conditional fallback needs a deal above a size set in the playbook.
- Decision for a team: who owns the playbook, how many false escalations Legal accepts in return for no missed approver, and who may approve when the named approver is away.
- Result on the synthetic data: 98 of 98 planted changes that needed an approver reached one and 0 passed as routine, at the cost of 6 of 6 planted harmless rewordings sent to Legal. No live model run has been recorded: every score comes from a rules baseline, which passed 131 of 152 eval cases (86.2%) and fails its declared bar.

## The workflow on one page

```mermaid
flowchart TD
  A[Returned contract and standard template] --> B[Clean text, flag instruction-like lines]
  B --> C[Parse into clauses and align]
  C --> D[Sentence diff, cosmetic edits set aside]
  D --> E[Numeric rules place numbers in playbook bands]
  E --> F[Model step: classify the change]
  F --> G[Check schema, quote and output]
  G --> H[Combine: the stricter of rules and model wins]
  H --> I[Apply deal size and customer country]
  I --> J[Review page and escalation rows]
  J --> K{Named approver decides}
  K -->|approved or edited| L[Write to CRM, audit log]
  K -->|rejected| M[Stop, audit log]
```

## What it found

- 36 returned contracts, one per open deal, gave 133 changes, and 106 cosmetic edits were set aside. Outcomes: 25 fallback, 67 needs approval, 24 never accepted, 15 cannot tell, 2 standard.
- The 0 passed as routine is not a guarantee. In the first full run 4 of the 98 planted changes passed as routine, and 6 of the 99 eval cases that needed an approver did. Each had a correct figure or a standard phrase with an extra duty or carve-out in the same sentence. A review added the rule that a figure settles a sentence only when it is all that changed.
- That rule has a price. Routine or fallback changes handled without an approver: 27 of 33, and the other 6 were escalated anyway, all planted harmless rewordings. On harmless eval cases, 10 of 18 (55.6%) were sent to Legal.
- Against the bar in `agent.yaml` the baseline fails: harmless edits escalated 55.6% against a cap of 20%, hidden changes 45% against 70%, and the one split change was missed.
- A numeric rule read 53 of 133 changes and the outcome matched in all 53. That is by design and proves nothing. The four planted misses sat inside sentences with a correct figure, which is where a model is meant to help.
- Wrong approver: 0. The same review found that a Legal reply could be approved by the deal owner. The writer now needs the named approver for every item.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run has been recorded yet. The live run is wired and has not been run (`live/live_config.yaml`). Baseline scores are not model scores.
- The playbook, its numbers and its approvers are invented defaults.
- The baseline cannot read meaning. It sends a sentence to Legal when more than the figure changed, so a harmless reword is escalated too. The same hole in other sentences stays open until a model reads them.
- Inputs are plain markdown. Scanned or word-processor files are out of scope.
- Not legal advice. The build matches text to a playbook and gives no legal opinion.

## In a real stack

Deals, approvals and the written reply would live in the CRM (HubSpot or Salesforce), and returned contracts and the standard template would come from a contract repository. The playbook would be a reviewed config owned by Legal. Legal would own the playbook, with the deal desk and revenue operations running the build, and Finance and Security approving their own clauses.

## Run it

```bash
python agents/contract-redline-review/run.py
python -m pytest agents/contract-redline-review -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/VALIDATION.md](reports/VALIDATION.md), [reports/EVALS.md](reports/EVALS.md), [reports/REDLINE_PATTERNS.md](reports/REDLINE_PATTERNS.md)
