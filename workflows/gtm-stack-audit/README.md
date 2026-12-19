# GTM stack audit

*A revenue tool audit that dates every saving at the renewal that carries it*

**From my work.** I run the GTM tool stack: bringing tools in, sunsetting others and consolidating the CRM, which cut tooling costs by about 65%.

## What this does for a revenue team

A revenue stack grows one purchase at a time. Two years on, seats sit unused, two tools do the same job, and a contract rolls over because nobody saw the notice date. This build audits an invented 22-tool stack. It works out cost per active user, which seats to drop at renewal, which tools overlap on work people really do, and the last day to give notice on each contract. Finance gets savings dated at the renewal that carries them.

## In short

- Rule: a seat is active if it made one key action in the last two months, and a seat used within four months is called quiet and kept. Seats are cut at renewal with 10 percent headroom. A tool pair overlaps when the weighted cover reaches 0.70.
- Boundary: savings start at the renewal date, never today. The system of record is never touched. The data has no termination fees, early-exit rights or vendor negotiation history.
- Decision for a team: what counts as active, how much headroom to keep, the overlap line, the lead time between deciding and giving notice (30 days), and which tools are never touched.
- Result on the synthetic data: the plan saves €31,728 to €46,644 a year (14.2% to 20.9% of the €222,720 spend), but only €21,895 to €30,983 of it lands in the next 12 months because savings start at renewal.

## The workflow on one page

```mermaid
flowchart TD
    A["Contracts, seats, usage, capabilities"] --> B["Load and check inputs"]
    B -->|"bad row"| Q["Quarantine file with a reason"]
    B --> C["Cost and active use per tool"]
    B --> D["Renewal calendar: notice and act-by dates"]
    B --> E["Overlap between every pair of tools"]
    B --> F["Data-flow risks"]
    C --> G["Seat right-sizing at the next renewal"]
    D --> G
    E --> H["Retire or replace candidates"]
    G --> I["Plan: quick, medium, large"]
    H --> I
    D --> I
    I --> J["Savings by rung, dated at renewal"]
    J --> K["Memo, validation, charts"]
    R["Tool request"] --> S["Rubric score"]
```

## What it found

The data is synthetic and the company invented, so these are results on made-up inputs, not on a real stack.

- The 22 tools cost €222,720 a year. Of 253 assigned seats, 23 are unused, 21 belong to leavers and 25 more are bought and assigned to nobody.
- The plan has 22 items. Run-rate saving is €31,728 to €46,644 a year (14.2% to 20.9% of spend). Only €21,895 to €30,983 of it lands in the next 12 months.
- Quick wins are €19,584 to €24,420, medium €12,144 and large €0 to €10,080. The large rung is a range from zero because it rests on a pilot.
- One notice deadline has already passed (Intent data, renews 2027-01-09, so nothing is booked before 2028-01-09). One more is open now (Conversation recording, notice by 2026-12-25).
- Weighted by real use, 2 of 231 tool pairs overlap. A plain count of shared capabilities flags 16 and would retire 12 tools against 2. The gap comes mostly from how the generated matrix was typed.
- The tool request rubric gave 7, 14 and 10 points out of 14 to three requests: decline, approve, pilot first.

![Renewal timeline with notice dates](reports/charts/renewal_timeline.png)

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result.
- Planted problems were written by the same build that finds them. Finding them shows the code agrees with its own test data.
- The large-rung thresholds were set after seeing which tool they picked. The overlap gap against a plain count also depends on how the generated tools list capabilities. A capability the keeper lists counts as carried even when nobody uses it there.
- Usage is monthly, so "the last 60 days" is two whole months. A seat used within four months is called quiet and kept. That fixes quarterly users, and a user who returns less often than that still looks unused. The four-month rule was added after the first run cut three quarterly users, so the validation no longer tests it independently.
- No termination fees, early-exit rights or vendor negotiation history are in the data. Prices are invented. Users moved onto a keeper tool are priced from the keeper's own renewal, so extra seats needed in the weeks before it are not costed.
- The uplift range (a quarter to three quarters won back) is a typed assumption.

## In a real stack

Contracts, renewal dates and notice periods would come from a contract register, seat assignments and monthly usage from the admin exports of each tool, and the user list from the CRM (HubSpot or Salesforce). The plan and renewal calendar would be shared with finance and the tool owners as a report. Revenue operations would own the audit, with finance and the owner of each tool.

## Run it

```
python workflows/gtm-stack-audit/run.py
python -m pytest workflows/gtm-stack-audit -q
```

A run rebuilds every output.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code.
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.
- [notes/CHANGELOG.md](notes/CHANGELOG.md).
- [reports/STACK_AUDIT.md](reports/STACK_AUDIT.md), [reports/VALIDATION.md](reports/VALIDATION.md), [reports/TOOL_REQUEST_RUBRIC.md](reports/TOOL_REQUEST_RUBRIC.md).
