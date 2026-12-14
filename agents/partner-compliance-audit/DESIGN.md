# Partner compliance audit: design

Package `partneraudit`. Theme: Customers and partners. Risk tier: high, because both outputs reach people outside the company.

## The business problem

1. Nethbrook sells partly through resellers and implementation partners. Before signing one, a salesperson and Legal trade emails for weeks about the applicant's documents.
2. After signing, nobody has time to read what about sixty partners publish about the product: prices, certification badges, savings promises, data-protection statements.
3. Problems are found by customers, months after a page went live.
4. This build does two jobs. Part A checks an application against the onboarding requirements and tells the applicant exactly what is missing. Part B reads only what changed on each partner's pages since last month and reports findings, with evidence, for a person to confirm.
5. A notice to a partner is a relationship matter. Nothing is sent until a named person approves the exact text.

## The workflow on one page

```mermaid
flowchart TD
  A[Application documents] --> B[Part A: read dates, names, amounts]
  B --> C[Result per applicant and manager queue]
  D[Monthly page snapshots] --> E[Diff against last month]
  E --> F[Rules: prices, names, statements, register]
  E --> G[Judge passage: model step]
  F --> H[Findings with quote, rule, severity]
  G --> H
  H --> Q[Status: new, persisting, resolved]
  Q --> J[Reviewer confirms or dismisses]
  J --> K[Notice drafted from rulebook wording]
  C --> L{Person approves}
  K --> L
  L --> M[Send, then audit log]
  J --> N[Allow list of dismissed passages]
  N --> F
```

## Inputs and outputs

Inputs, all generated with the seed in `config.yaml` and committed in `inputs/`:

- `rulebook.yaml`: the onboarding requirements and the content rules, each with id, severity, plain description, remedy wording and the reason it exists.
- `applications/A-01` to `A-14`: text documents per applicant.
- `partners.csv`, `certification_register.csv`, `reference_permissions.csv`: the 58 partners, certification dates, and which customers a partner may name.
- `snapshots/<month>.jsonl`: one file per month, one line per page, for 2026-06 to 2026-11.
- `reviewer_desk.csv`: what the human reviewer decides about each finding, keyed by rule and passage. It stands in for a person. It is an input feed, not the answer key.
- Shared data: `data/out/products.csv` (list prices, tier and product names) and `data/out/accounts.csv` (customer names).

Outputs: `out/onboarding/<applicant>.md` and `out/onboarding/queue.csv`; per month `out/findings/<month>.csv`, `out/notices/<month>/<partner>.md`, a proposal queue and an audit log; `out/state/` (findings register, allow list); `out/outbox/` (what was sent after approval); `reports/` and `notes/VALIDATION.md`.

## Rules and their defaults

| Rule | Default | Reason |
| --- | --- | --- |
| Registration document age | issued within 12 months of the as-of date | An old extract may not show the current legal state. |
| Minimum liability cover | EUR 1,000,000 per claim | Below that, one dispute could exceed the cover. |
| Entity name match | ignore case, spacing, punctuation, legal suffix (S.r.l., SRL, GmbH, S.L., Ltd and similar) and "&" against "and" | These are formatting. A different trading name is a real mismatch. |
| References | at least two | One reference cannot be told from a friend. |
| Certified consultants | at least one, certificate still valid | The partner promises delivery skill. |
| Diff unit | the passage (a block between blank lines) | A page is too coarse and a sentence too fine. |
| Trivial change | a passage that differs only by a date or by whitespace is skipped | The footer date changes every month and means nothing. |
| Rules that need outside state | run on every page every month | A certification can lapse while the page stays the same. The diff alone would never see it. |
| Passage rules | run on new and changed passages, carried forward while the passage stays | Re-reading unchanged text costs reviewer time and model calls. |
| Cue screen | only passages with a claim cue go to the model step | Most passages are plain description. The screen is measured, not trusted. |
| Percentage "off list" | acceptable | It states no new price and names the published list as its base. |
| Dismissed passages | allow list of rule plus passage fingerprint, never raised again | The same wording is not shown to the reviewer twice. |
| Persisting high-severity finding | escalated | A high-severity problem that survives a month needs a person with authority. |
| Model budget | 400 calls and 40,000 output tokens per month | A runaway loop must stop. Items left over go to a person. |
| Notice language | English, quote kept in the page language | The rulebook wording is English. |

The model step is `judge_passage`. Given one passage and the judgement rules (guaranteed results, features the product does not have), it returns violation, acceptable or cannot tell, the rule id, a quote and one sentence of reasoning. The baseline handler is keyword and pattern rules in four languages. The live model is wired and has not been run.

## What working means

1. Every planted gap in the 14 applications is reported with the requirement quoted, and the two complete applications and the two formatting-only variants are reported ready.
2. Entity-name matching accepts suffix and spacing differences and flags a different trading name.
3. Dates in three formats and amounts in four formats are read correctly. An unreadable date is reported as unreadable, not as missing.
4. An unchanged page is skipped. A page whose only change is a footer date is skipped as trivial. Both are counted.
5. The lapsed-certification case produces a finding in the month the certification lapses although the page text did not change.
6. A percentage off list is not a price finding. A price that differs from list is.
7. Every model finding carries a quote that appears in the passage. Ungrounded findings are dropped and counted.
8. A cannot-tell answer, a failed model step and instruction-like text each reach the reviewer as a question, never as a finding and never dropped.
9. A finding has the same identity next month, so it becomes persisting, and resolved once it is gone. Persisting high-severity findings escalate.
10. A dismissed passage is not raised again.
11. No notice and no applicant result is written to the outbox without an approved proposal. The run shows one approved, one rejected, one edited then approved and one refused because the file changed after approval.
12. The audit log of each month verifies end to end.
13. The call cap stops the model step cleanly and the rest goes to a person.
14. The pipeline gives identical output with `answer/` and `evals/` removed.
15. On the eval set, recall on high-severity violations reaches 0.95 for the back end used without a person checking every output. The baseline's scores are reported against the bar whether or not it passes.

## When an input is missing, late, duplicated or malformed

- Missing application document: reported as missing, with the requirement quoted. Empty or unreadable document: reported as unreadable.
- Missing month file or malformed JSON line: the line or month is quarantined with a reason in `out/quarantine.csv`. The other months run.
- First month has no previous snapshot: every passage counts as new, and the report says so.
- A page that disappears: its open findings become resolved, with the reason "page removed".
- Duplicate page line for one partner and page: the later line wins and the duplicate is counted.
- Missing certification register or rulebook: the run stops with one clear message before any output.
- Model step fails twice or returns text that fails the schema: the passage goes to the reviewer as "not judged", with the reason.
- Proposal edited after approval, expired, or audit log tampered with: refused by the kit and logged.

## What is left out, and why

- Fetching pages. Snapshots stand in. A real fetch adds robots rules, rate limits and pages that fail to load, and the build would need a failed-fetch state per page.
- Reading images, PDFs and scripts on a page. Only text.
- Judging claims in languages other than the four generated.
- Sending real email. The outbox is a folder.
- Automatic escalation outside the audit. Escalation is a flag in the report.

## Decisions made while building

- The rules baseline was written before the eval cases and was not tuned afterwards. Its scores are a floor, not a model result.
- A question to the reviewer ("cannot tell") is asked once per passage version. The reviewer's answer to a question is not modelled.
- An escalated finding gets one second notice, when it has been open for two months.
- Cue screen: only passages with a claim cue go to the model step. The run reports how many planted violations the screen would have missed.
- Allow list: a dismissed passage is not raised again while its text is unchanged. State rules key the allow list on the finding id plus the quote.
- Audit logs and approval queues are kept per month, so the kit's file costs stay small.
- The reviewer is an input file (`reviewer_desk.csv`) and one planted reviewer error shows what the allow list can hide.
