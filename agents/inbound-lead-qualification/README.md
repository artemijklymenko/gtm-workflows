# Inbound lead qualification

*Every inbound lead read, routed and answered before a person opens it*

**From my work.** I rebuilt inbound qualification on Clay and then moved it to Apollo, with the Claude and OpenAI APIs scoring fit and writing a brief per account. First touch went from about two days to almost immediate, and reps saved 3 to 5 hours a week.

## What this does for a revenue team

A web form lead is worth most in the first minutes, and most teams answer in days. The wait is reading the free text, looking the company up, working out whose lead it is and writing the first email. This build does all of that the moment the form arrives. Sales gets a qualified lead with a drafted reply waiting for approval. Marketing gets a daily list of what was discarded and why. Nothing leaves the company until a rep approves it.

## In short

- Rule: a decision table in config turns intent, fit and coverage into a route: account executive hand-off, SDR, nurture, the customer's owner or discard.
- Boundary: a hand-off to an account executive needs a stated team of 20 or more field workers. Response targets are 15 working minutes for an account executive, 60 for a buying lead with an SDR and 240 for the rest. A dismiss guard stops a discard when the lead shows strong fit, a team of 20 or more, or a start date inside a quarter.
- Decision for a team: the team-size line, the response targets, and whether a rep may send without approval (none may here).
- Result on the synthetic data: of 429 leads, 311 went to a person, 28 to nurture and 90 were discarded. 0 buying-intent leads were discarded or left without a person, at the price of 48 of 169 non-buying leads (28.4%) reaching an SDR or AE. No live model run exists: every score comes from a rules baseline, which passed 75 of 105 eval cases and missed its bar.

## The workflow on one page

```mermaid
flowchart TD
  A[Form submission] --> B[Intake: validate, drop repeats, quarantine bad rows]
  B --> C[Clean and fence the text, flag instruction-like phrases]
  C --> D[Match to a CRM account and contact]
  D --> E[Enrich from the stand-in table]
  E --> F[[Model step: read the message]]
  F --> G[Check quotes against the source]
  G --> H[Fit from rules]
  H --> I[Decision table and dismiss guard]
  I --> J[Assign: owner, then coverage, then fair rotation]
  J --> K[[Model step: draft the reply]]
  K --> L[Reply checks]
  L --> M[CRM writes, applied and logged]
  L --> N[Rep approves, edits or rejects]
  N --> O[Reply sent, audit log verified]
```

## What it found

- 449 form lines came in. 12 repeats were dropped, 8 malformed lines were quarantined with a reason, and 429 leads were processed.
- 0 buying-intent leads were discarded or left without a person. The baseline read 38 of 212 buying leads as something else and each still reached a person. The price: 48 of 169 non-buying leads (28.4%) also reached an SDR or AE. The zero is a result on this data, not a guarantee.
- The baseline passed 75 of 105 hand-labelled eval cases and missed its declared bar. Intent accuracy is 80.0% against a bar of 90%.
- The baseline read intent correctly for 362 of 414 leads (87.4%), and routes match the answer key for 369 of 427 (86.4%). The guard flagged 10 of 10 instruction-like messages.
- In the simulation, 197 of 212 in-hours leads had a rep decision inside their target. That follows from an assumed rep delay (median 7 working minutes), not a measurement.
- The step to cut is enrichment for leads that already match a CRM account: 291 lookups with it, 219 without, 72 fewer, and 0 routes changed.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run has been recorded yet. The live run is wired through `live/live_config.yaml` and has not been run. Baseline scores are not model scores.
- Rep approval time is an assumption (log-normal, median 7 working minutes), not a measurement. The 18-second draft time is the configured step times added up.
- The baseline reads four languages by keyword and misses buying messages without product words. Enrichment is a stand-in table with planted gaps and wrong values.
- The instruction-phrase scan is a tripwire, not the protection. A reworded instruction passes it. What holds is the checked output, the written routing rules and a rep's approval before any send.

## In a real stack

The form feed and the lead, account and owner records would live in the CRM (HubSpot or Salesforce), company lookups would come from an enrichment provider (Apollo, Clay or ZoomInfo), and replies would go out by email after a rep approves them. The decision table would be a reviewed config under a workflow automation tool (n8n or Make) with a model step (Claude or OpenAI API). Revenue operations would own the table and the audit log, with sales and marketing as users.

## Run it

```bash
python agents/inbound-lead-qualification/run.py
python -m pytest agents/inbound-lead-qualification -q
```

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/LEAD_FLOW.md](reports/LEAD_FLOW.md), [reports/EVALS.md](reports/EVALS.md)
