# Partner compliance audit

*Partner compliance audit: applications checked against the rules, and each month only the changed passages read*

**From my work.** I built two audit agents: one checks a prospect's documentation before the sale, which replaced days to weeks of back-and-forth with Legal, and one audits every new page of about 60 existing clients each month.

## What this does for a revenue team

Nethbrook sells partly through about sixty resellers and implementation partners. This build checks a new partner's application against the onboarding requirements before Legal sees it. Each month it reads only the partner page passages that changed and reports rule breaks with the quote as evidence. Rules that depend on outside state, such as the certification register, run on every page every month. Nothing reaches a partner or an applicant until a named person approves the exact text.

## In short

- Rule: an application is checked for missing or out of date documents. Each month the diff skips unchanged passages and nine content rules run on the rest. Findings carry a quote, a rule and a severity, and a reviewer confirms or dismisses each one before a notice is drafted from the rulebook's wording.
- Boundary: state rules run on every page every month, because a certificate can lapse while the page stays the same. A finding still open after two months is escalated once. The eval bar is 90%.
- Decision for a team: who the reviewer is, whether an escalation goes to Legal or the partner manager, and whether a dismissal expires.
- Result on the synthetic data: after the first month the diff skipped 97.0% of passages, and all 4 hidden-state lapses were found in the month they lapsed. No live model run has been recorded: every score comes from a rules baseline, which passed 78 of 120 eval cases (65.0%) against a 90% bar.

## The workflow on one page

```mermaid
flowchart TD
  A[Application documents] --> B[Part A: dates, names, amounts]
  B --> C[Result and manager queue]
  D[Monthly page snapshots] --> E[Diff against last month]
  E --> F[Rules on changed passages]
  E --> G[Model step: judge passage]
  D --> S[State rules on every page]
  F --> H[Findings with quote]
  G --> H
  S --> H
  H --> Q[Reviewer confirms or dismisses]
  Q --> K[Notice from rulebook wording]
  C --> L{Person approves}
  K --> L
  L --> M[Send, then audit log]
```

## What it found

- On the independent eval set the rules baseline passed 78 of 120 eval cases (65.0%) against a 90% bar. Recall on high-severity violations was 0.647 against a bar of 0.95. By rule: C02 recall 0.647, C06 recall 0.421.
- It passed 46 of 49 typical cases, 19 of 33 borderline and 1 of 22 hard ones. On the generated pages it found C02 at 0.914 recall and C06 at 0.862, because the planted violations share wording with the rules. The claim-cue screen in front of the model would not pass 5 of 53 violation passages.
- Part B planted 62 violations. The mechanical rules found every one. 2 violations were never detected.
- After the first month the diff skipped 97.0% of passages (8,863 of 9,136). The model step made 190 calls for 1,972 audited passages.
- Onboarding: 14 applications, 4 ready, 10 with named gaps. All 14 matched the planted state, which is easy by construction. A review fed other formats and found two gaps, both fixed.
- The allow list kept 17 items off the reviewer's desk, against 71 reviewer decisions, but hid 1 real violation after a reviewer error. Rule C08 produced 2 of 73 distinct findings, both low severity.

## Limits

- The data is synthetic and the company is invented. No real-world result is claimed. The reviewer is simulated from an input file, and a real reviewer disagrees more.
- No live run has been recorded. The wiring is in `live/`, with `run: false`. Baseline scores are not model scores. The hard eval cases sit outside the baseline's word lists, so 65% is a stress score, not an average.
- A finding is identified by its whole passage. One new sentence in the same paragraph closes the old finding and opens a new one.
- A dismissal has no expiry, and a dismissed passage is hidden on every partner that uses the same wording.
- A real fetch adds robots rules, rate limits and pages that fail to load. None are modelled. Languages covered are English, German, Spanish and Italian.
- Dates are read day first. A month-first date such as 03/04/2026 is read as 3 April.

## In a real stack

Application documents would sit in a document store, partner pages would come from a partner portal or website snapshots, and partner records and approvals would live in the CRM (HubSpot or Salesforce). A workflow automation tool (n8n or Make) with a model step (Claude or OpenAI API) would run the monthly diff. Partnerships would own the reviewer queue with Legal, and revenue operations would run the build.

## Run it

```bash
python agents/partner-compliance-audit/run.py
python -m pytest agents/partner-compliance-audit -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/EVALS.md](reports/EVALS.md), [reports/TREND.md](reports/TREND.md)
