The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

A customer returns the standard agreement with edits. The deal owner cannot tell a routine edit from a serious one, so everything waits in Legal's queue. This build compares each returned contract with the standard template and a written playbook. It sets cosmetic edits aside and sorts each real change into routine, pre-approved fallback, or needs a named approver. The deal owner gets a one-page review per deal. Suggested replies are playbook wording only. The build writes no contract language of its own.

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

## See it run

Deal D00633 came back with two real changes and two cosmetic ones. Payment moved from 30 to 45 days on a deal worth more than the playbook's minimum, so the deal owner may offer the pre-approved wording. The liability cap was replaced by "no limit", which goes to Legal. A moved clause and a renumbering were set aside. These lines are copied from `out/reviews/D00633.md`.

```text
**Summary:** 2 changes: 1 fallback available, 1 for Legal. 2 cosmetic edits set aside.
- Cosmetic edits set aside: moved clause 1, renumbering 1.
### 1. Fees and Payment: Pre-approved fallback available
- After: Each invoice is payable within forty-five (45) days of the invoice date.
- Outcome: Pre-approved fallback available. Approver for any reply: Deal owner (Alina Rusu).
### 2. Limitation of Liability: Not acceptable under the playbook
- After: There is no limit on either party's liability under this Agreement.
- Outcome: Not acceptable under the playbook. Approver for any reply: Legal.
```

## Results on the test data

All data is synthetic. The numbers below come from `out/run_summary.json`, `reports/VALIDATION.md` and `reports/EVALS.md`.

- 36 returned contracts, one per open deal, gave 133 changes. 106 cosmetic edits were set aside.
- Outcomes: 25 fallback, 67 needs approval, 24 never accepted, 15 cannot tell, 2 standard.
- Planted changes that needed an approver: 98. The rules baseline sent 98 of them to one. 0 passed as routine.
- Routine or fallback changes handled without an approver: 27 of 33. The other 6 were escalated anyway. All six are planted harmless rewordings.
- Wrong approver: 0. Reported changes that match nothing planted: 0. That count is not a false alarm rate. The false alarm that costs Legal time is the harmless edit sent to Legal: 6 of 6 planted rewordings here, and 10 of 18 harmless eval cases (55.6%).
- On the 152 eval cases the baseline passed 131 (86.2%). Against the bar declared in `agent.yaml` it fails: harmless edits escalated 55.6% against a cap of 20%, hidden changes 45% against 70%, the one split change missed.

The zero above is not a guarantee. A rules baseline reads figures and phrases, not meaning. In the first full run 4 of the 98 planted changes passed as routine, and 6 of the 99 eval cases that needed an approver did. Each had a correct figure or a standard phrase with an extra duty or carve-out in the same sentence, for example "within 48 hours, and shall reimburse the Customer's costs". A separate review added one rule: a figure settles a sentence only when the figure is all that changed. Any other new or removed word sends the change to Legal. That closed the known cases and raised the harmless escalation rate, which is the price of the rule. The same hole in other sentences stays open until a model reads them, and a person reads every contract's summary before anything goes out.

![Routine changes kept with the deal owner and serious ones that got through](../reports/charts/escalations_avoided_and_missed.png)

## Where the model is used, and where it is not

| Step | Rules or model | Why |
| --- | --- | --- |
| Parse and align clauses | Rules | Headings and text overlap are exact enough. |
| Sentence diff and cosmetic check | Rules | A narrow rule errs towards escalation. |
| Read numbers (digits and words) | Rules | Exact, and checked by a second oracle. |
| `classify_change` | Model, rules baseline here | Wording decides the answer when no number does. |
| Combine, deal context, wording, approver | Rules | The playbook names the approver and the text. |
| Approval and write | Person | A reply to a customer is a commitment. |

## How the parts work

| Part | What it does |
| --- | --- |
| `playbook.yaml` | Positions, numeric bands, fallbacks, approvers, never-accepted terms. Invented defaults. |
| `redline/parse.py`, `align.py`, `diff.py` | Clauses, alignment, sentence diff, cosmetic rules. |
| `redline/numeric.py` | Numbers placed in playbook bands. A floor the model cannot loosen. |
| `redline/decide.py` | Model call, schema check, quote grounding, combine, budget. |
| `redline/review.py`, `approvals.py` | Review pages, escalation rows, proposals, audit log. |
| `redline/reports.py` | Patterns, validation, evals, charts. |
| `answer/`, `evals/` | Planted truth and eval cases. The pipeline never reads them. |

Shared docs: [glossary](../../../docs/GLOSSARY.md), [running the repo](../../../docs/RUNNING.md), [the invented company](../../../company/README.md). Payment terms that are not standard would feed the existing `quote-approval-routing` policy. That build is not changed here.

## Run it

```text
python agents/contract-redline-review/run.py
python -m pytest agents/contract-redline-review -q
```

The run rebuilds every input, answer, review page and report from the seed in `config.yaml`. Two runs give the same files. The live model run is wired and has not been run. It needs `run: true` in `live/run_request.yaml` and a key in the environment. See `live/live_config.yaml`.

## When it stops working

| Symptom | What the build does | What to do |
| --- | --- | --- |
| Contracts folder or template missing | Stops with one message, exit code 2 | Restore the folder and rerun. |
| Contract empty, malformed or a duplicate | Quarantined with a reason in `out/quarantine.csv` | Fix the file. Other deals still get pages. |
| Playbook missing or broken | Stops with one message naming the problem | Fix `playbook.yaml`. |
| Model step fails or returns an invalid answer | The change goes to Legal with the reason | Check the model and rerun. |
| Call or token cap reached | Remaining changes go to Legal with the reason | Raise the cap in `config.yaml`. |
| Quote not found in the changed text | The quote is dropped and the change goes to Legal | None. Count is in `run_summary.json`. |

## The step to cut

The portfolio view in `reports/REDLINE_PATTERNS.md` is nice to have. It does not route a single change. Cut it first if time is short.

The other candidate is the model on sentences where a number already decides. This run cannot settle that. A numeric rule read 53 of 133 changes and the final outcome matched the numeric outcome in all 53. That match is by design and proves nothing: the number is a floor that wins ties, and the baseline contains the same reading. The four planted misses sat inside sentences with a correct figure, which is where a model is meant to help. Only a recorded live run can show whether it does, so the model stays.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run has been recorded yet. Baseline scores are not model scores.
- The playbook, its numbers and its approvers are invented defaults.
- The baseline cannot read meaning. It sends a sentence to Legal when more than the figure changed, so a harmless reword is escalated too.
- Inputs are plain markdown. Scanned or word-processor files are out of scope.
- Not legal advice. The build matches text to a playbook and gives no legal opinion.

## Decisions a team would need to make

1. Who owns the playbook, and how often is it reviewed?
2. Which positions deserve a pre-approved fallback next? `reports/REDLINE_PATTERNS.md` ranks them.
3. What deal size should unlock each conditional fallback?
4. How many false escalations will Legal accept in return for no missed approver?
5. Where do approved replies get written: the CRM, the contract tool or email?
6. Who may approve a reply when the named approver is away?
7. When a customer asks for less than a fallback allows (35 days against a 45 day fallback), the review offers the playbook wording word for word, which is 45 days. Should the playbook hold a wording per figure, or should the deal owner ask Legal?

## What broke while building it

- A separate review found that 4 of 98 planted changes and 6 eval cases needing an approver passed as routine. Each kept a standard figure or phrase and added a duty or carve-out in the same sentence. The numeric reading and two phrase rules were being trusted for the whole sentence. They now count only when the figure is all that changed. The misses are 0 on both sets. Harmless edits sent to Legal rose to 55.6%.
- A clause reference ("clause 4") was blanked before comparing, so a reference pointed at another clause counted as a cosmetic edit. Found by editing one reference in a copy of the template. References now follow the renumbering and a retarget is a change. The generator had left stale references in four contracts, so those were fixed too.
- The approval check allowed anyone except the proposer. A Legal reply could be approved by the deal owner. Found by approving one that way. The writer now needs the named approver for every item and refuses a proposal that has no person's approval.
- "In all 53 changes a numeric rule read, the outcome equals the numeric outcome" was offered as evidence. It is true by construction, so the claim was withdrawn.
- "False alarms: 0" in the validation report counted unplanted findings, not escalated harmless edits. The report now states both.
- Eval labels were checked on 20 cases by reading them against the playbook. None needed changing.
