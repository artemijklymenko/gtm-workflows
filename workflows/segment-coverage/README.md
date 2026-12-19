# Segment coverage

*Segment performance and coverage model*

**From my work.** I allocate segments to AEs by each AE's performance in that segment, and sunset segments after reviewing their performance and the pipeline they generate.

## What this does for a revenue team

This model helps a VP Sales and a CEO decide which account executives (AEs) cover which segments, and which segments are not earning their coverage. It separates what the numbers support from the judgment call a sales leader still has to make.

It pulls each rep's win rate toward the rate of the other reps in the same segment, and recommends a change only when the evidence clears a stated bar. Anything under the bar is shown as a lead or a watch item, not as a finding.

## In short

- Rule: a rep-by-segment cell is flagged only with at least 12 closed deals and a 95 percent probability that its rate differs from the other reps. A segment is a cut candidate only if it clears its own 95 percent bar and its bookings per slot are low. Both bars are set by how many flags shuffled data raises by chance.
- Boundary: a flag goes on a watch list and moves nobody. The model makes no hiring call, and the last step stays with a person.
- Decision for a team: whether to use a lower bar for a cheap, reversible step such as reducing Healthcare Mid-Market from 3 AEs to 2. That choice is outside the model and has to be written down by a person.
- Result on the synthetic data: no rep move and no segment cut is recommended, because the weakest segment is 94% likely below its expected rate against a 95% bar.

## The workflow on one page

```mermaid
flowchart TD
  A["Closed deals and open pipeline"] --> B["Rep-by-segment cells with evidence labels"]
  B --> C["Mix-adjusted, shrunk rates (exact Beta)"]
  C --> D["Flags: both rates uncertain"]
  S["Rep bar chosen by a false-flag rule (shuffled owners)"] --> D
  C --> E["Segment scorecard and sunset test"]
  S2["Segment bar chosen by a false-flag rule (shuffled outcomes within source)"] --> E
  D --> F["Watch list with counter-evidence"]
  D --> G["Optional line for managers"]
  E --> H["Segment finding: a cut only if the bar is cleared, otherwise a lead"]
  G --> I["Impact range (optional line only)"]
  D --> J["Checks: shuffled owners, colleague removed, mature deals, 72-setting grid, first three quarters"]
  F --> K["Decision memo"]
  H --> K
  I --> K
  J --> K
  K --> L["Review with the two sales managers"]
  L --> M["CRM changes: owner fields and routing rules"]
```

Output is a decision memo for review with the two sales managers, and only then any CRM changes.

## What it found

- Healthcare Mid-Market won 1 of 28 closed deals, against 14.7% expected from its deal mix. The chance its true rate is below that is 94%, under the bar of 95%, so it is a lead and not a finding.
- The watch list holds one cell (Sofie Dahl in Retail Mid-Market, 9 of 23). Shuffling the deal owners flags at least one cell in about 1 of 5 runs (20%), so it cannot be told apart from chance.
- Only 4 of 27 rep-by-segment cells have 25 or more closed deals.
- The first build's headline exchange was an artifact. 9 of the AE's 16 wins sat in one cell, and without it she had 7 wins against 6.5 expected. The independent review caught it and it was removed.
- The earlier recommendation to cut Healthcare Mid-Market rested on an 80% segment test never checked against chance. Calibrated like the rep test, the bar is 95% and the cut falls to a lead.
- Of 16 planted pairs, the model recovered 1, found 15 to be not enough evidence and got 0 wrong. At an 80% bar it recovers 4, but that bar flags 3.7 cells per run by chance.

## Limits

- Synthetic data on an invented company. The model claims no real-world result.
- A planning model, not a live system. It runs once on a CSV export and nothing is connected to a CRM.
- One year of data is thin. Even the segment evidence stops just short of the bar.
- The rule that sets the bar was written after the answer key was read, so the bar was not fixed in advance of the key.
- The first analysis was written without consulting the answer file, which was in the repository throughout.
- About 196 new-business deals are still open and excluded from every rate, so the closed sample leans toward faster deals.

## In a real stack

Closed deals, open pipeline, rep and segment fields would be read from the CRM (HubSpot or Salesforce), and the territory plan would hold the owner fields and routing rules that any approved change updates. Revenue operations would own the model and run it each quarter for sales leadership.

## Run it

```
python workflows/segment-coverage/run.py
python -m pytest workflows/segment-coverage -q
```

A run rebuilds every output. CI also runs `python workflows/segment-coverage/validate.py`, which rewrites the comparison with the planted behaviours.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/VALIDATION.md](notes/VALIDATION.md), [notes/CHANGELOG.md](notes/CHANGELOG.md)
- [reports/COVERAGE_MEMO.md](reports/COVERAGE_MEMO.md), [reports/PERFORMANCE_TABLES.md](reports/PERFORMANCE_TABLES.md)
