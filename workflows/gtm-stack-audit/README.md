# A revenue tool audit that dates every saving at the renewal that carries it

## What this does for a revenue team

A revenue stack grows one purchase at a time. Two years on, seats sit unused, two tools do the same job, and a contract rolls over because nobody saw the notice date. This build audits an invented 22-tool stack for Nethbrook. It works out cost per active user, which seats to drop at renewal, which tools overlap on work people really do, and the last day to give notice on each contract. Revenue operations gets a dated plan. Finance gets savings that start on a renewal date, not today, with a range where a negotiation decides. Tool owners get a list of what they would lose. See the [glossary](../../docs/GLOSSARY.md) for terms.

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

## See it run

One tool followed from input to plan: Data enrichment B, a second enrichment tool beside Data enrichment A.

```
K04,T04,12,per_seat_month,55.00,annual,12,2026-02-20,2027-02-20,30,true,,
T04,Data enrichment B,Data enrichment,Marketing,per_seat_month,7920.00,7920.00,12,10,2,4,0,2,1,0,1,2,0,0.5000,1980.00,5.67,4.00,-29.4,falling
T03,T04,3,0.8800,1.0000,1.0000,0.6000,1.0000,1.0000,true,true,T04,T03,T04,T03,"both directions covered, fewer active users goes",11,4,false,,
T04,Data enrichment B,K04,2027-02-20,12,true,30,2027-01-21,2026-12-22,82,52,upcoming,7920.00,7920.00,0,2027-02-20,2027-01-21,Renews automatically unless notice is given by the deadline
| M02 | Data enrichment B | Retire Data enrichment B and move its users to Data enrichment A | €5,904 | €4,677 | 2027-02-20 | medium (4) | medium | 2027-01-21 | Head of Marketing |
```

The contract line says 12 seats at 55.00 a month, renewing on 2027-02-20 with 30 days of notice. Four people made a key action in the last two months, so the cost per active user is 1980.00. Everything in Data enrichment B is carried by Data enrichment A (cover 1.0000), and A is used by 11 people. So the pair is flagged and Data enrichment B is the one to retire. Notice is due by 2027-01-21 and the decision by 2026-12-22. The saving is 5904 EUR a year, not 7920, because two of its users need new seats on A. Only 4677 EUR of it lands before 2027-11-30, since nothing starts before 2027-02-20.

## Results on the test data

The data is synthetic and the company invented, so these are results on made-up inputs, not on a real stack.

- The 22 tools cost €222,720 a year. Of 253 assigned seats, 23 are unused, 21 belong to leavers and 25 more are bought and assigned to nobody. Three more sit idle for two months but were used within four, so they are called quiet and kept.
- The plan has 22 items. Run-rate saving is €31,728 to €46,644 a year (14.2% to 20.9% of spend). Only €21,895 to €30,983 of it lands in the next 12 months.
- Quick wins are €19,584 to €24,420, medium €12,144 and large €0 to €10,080. The large rung is a range from zero because it rests on a pilot.
- One notice deadline has already passed (Intent data, renews 2027-01-09, so nothing is booked before 2028-01-09). One more is open now (Conversation recording, notice by 2026-12-25).
- The CRM and Sales engagement A are left alone. The second is heavily used and 11% of spend.
- Weighted by real use, 2 of 231 tool pairs overlap. A plain count of shared capabilities flags 16 and would retire 12 tools against 2. The gap comes from how the matrix was typed: each small tool has one main capability (80 to 95 percent of its use) and small side entries, which a plain count weighs the same as the main job.
- The tool request rubric gave 7, 14 and 10 points out of 14 to three requests: decline, approve, pilot first.

![Annual cost against active users](reports/charts/cost_vs_use.png)

![Renewal timeline with notice dates](reports/charts/renewal_timeline.png)

![Savings by rung](reports/charts/savings_by_rung.png)

[`reports/STACK_AUDIT.md`](reports/STACK_AUDIT.md) is the memo. [`reports/VALIDATION.md`](reports/VALIDATION.md) compares what was found with what was planted, including the three quarterly users the first version cut.

## How the parts work

| Part | What it does | Where |
|---|---|---|
| Input generator | Writes tools, contracts, users, seats, monthly usage and a capability matrix, plus an answer key | `stackaudit/generate.py`, `stackaudit/spec.py` |
| Loader | Checks every row and sets bad ones aside with a reason | `stackaudit/load.py` |
| Cost and usage | One definition of an active seat, seat classes, cost per active user, trend | `stackaudit/usage.py` |
| Right-sizing | Seats to hold after renewal, with headroom and contract floors | `stackaudit/rightsize.py` |
| Overlap | Weighted cover for each pair, plain count for comparison, which tool goes | `stackaudit/overlap.py` |
| Renewal calendar | Notice deadline, act-by date, status, saving date | `stackaudit/renewals.py` |
| Data-flow risks | Personal data not in the CRM, CRM writers without an owner, no administrator | `stackaudit/risk.py` |
| Plan | Quick, medium and large items with ranges, effort, risk and owner | `stackaudit/plan.py` |
| Request rubric | Seven questions, a score and an outcome | `stackaudit/rubric.py`, [`reports/TOOL_REQUEST_RUBRIC.md`](reports/TOOL_REQUEST_RUBRIC.md) |
| Reports | Memo, validation, charts | `stackaudit/reports.py`, `stackaudit/validation.py`, `stackaudit/charts.py` |

Every rule and threshold is in `config.yaml`. The design, with the reason for each default, is in [`DESIGN.md`](DESIGN.md).

## Run it

```
pip install -r workflows/gtm-stack-audit/requirements.txt
python workflows/gtm-stack-audit/run.py
python -m pytest workflows/gtm-stack-audit -q
```

The run rebuilds the inputs, the answer key, `out/` and `reports/` from one seed. See [RUNNING.md](../../docs/RUNNING.md) for the shared setup. The company is described in [company/README.md](../../company/README.md).

## When it stops working

| Feed | How it is noticed | What the build does | Check first |
|---|---|---|---|
| Any input file | File missing, empty, or a column absent | The run stops with one line, for example "Input file missing: contracts.csv" | Whether the export ran and kept its header |
| A row in seats, usage, contracts, tools, users or capabilities | A value fails its check (duplicate, unknown user, negative count, bad date, renewal not start plus term, stale renewal) | The row goes to `out/quarantine.csv` with a reason. The memo counts them | The reason column, then the source system |
| A contract | A price, seat count or notice period far outside a sane range | The row is quarantined with the limit it broke |
| A contract | No valid contract for a tool | The tool is not costed and a warning names it. If no contract is valid the run stops | `out/quarantine.csv` for that tool |
| Capability matrix | Levels outside 1 and 2, or usage shares not adding to 1 | The tool is left out of overlap and a warning names it | The usage export behind the shares |
| Usage | A seat-month has no row | Counted as zero actions and a warning gives the count. If more than a quarter of the seats have no row in a month of the last two, the run stops, because every seat would look unused | Whether the export was cut off before the last month |
| Seats against contracts | More seats assigned than bought | Reported as a true-up risk | The contract and the assignment list |
| Memo and README | Numbers drift from the files | The doc tests fail | Re-run, then update the README |

## The step to cut

The large rung. It has one item, books nothing in its low case, and its high case is €10,080 of the €46,644 total. Effort is high. The saving depends on a pilot the data cannot run, and the same tool already gets a seat cut in the quick rung. The weighted overlap score stays: it flags 2 pairs where the plain count flags 16, and a plain count would retire the webinar platform because other tools list its side features, while webinar hosting, most of its use, is covered by nothing else. The size of that gap is a property of the generated matrix, so the evidence for weighting is the webinar case, not the 2 against 16.

## Limits

- The data is synthetic and the company invented. Nothing here is a real-world result.
- Planted problems were written by the same build that finds them. Finding them shows the code agrees with its own test data.
- The large-rung thresholds were set after seeing which tool they picked. The overlap gap against a plain count also depends on how the generated tools list capabilities. A capability the keeper lists counts as carried even when nobody uses it there.
- Usage is monthly, so "the last 60 days" is two whole months. A seat used within four months is called quiet and kept. That fixes quarterly users, and a user who returns less often than that still looks unused. The four-month rule was added after the first run cut three quarterly users, so the validation no longer tests it independently.
- No termination fees, early-exit rights or vendor negotiation history are in the data. Prices are invented. Users moved onto a keeper tool are priced from the keeper's own renewal, so extra seats needed in the weeks before it are not costed.
- The uplift range (a quarter to three quarters won back) is a typed assumption.

## Decisions a team would need to make

1. What counts as active: one key action in two months here. A stricter bar removes more seats.
2. How much headroom to keep above needed seats (10 percent here).
3. The overlap line (0.70) and whether a pair at 0.69 deserves a review.
4. How much lead time to leave between deciding and giving notice (30 days).
5. Whether admin and integration seats are always protected.
6. What share of an uplift to plan on winning back.
7. The effort and risk rules for a retire or replace item, and who signs one off.
8. Which tools are never touched (the system of record here).

## What broke while building it

- A separate review found the plan cutting the seats of three quarterly users, because the two-month test cannot tell them from people who stopped. It was found by reading the validation misses against the plan. Seats idle for two months but used within four are now quiet and never cut. A user who returns less often than that is still missed.
- The same review fed the loader a usage export with the last month removed. The run went on, every seat looked unused and the saving rose. It now stops when a recent month is missing for more than a quarter of the seats.
- A contract price of 75 million a seat was accepted and priced into the plan. Prices, seat counts and notice periods outside set limits are now quarantined.
- Mutations of the protected-tool guard and of who moves on a retire passed every test. Both now have tests that fail when the check is removed.
- The doc test held a list of real vendor names. The list and its test were deleted.
- The gap between 2 weighted pairs and 16 plain pairs was found to come mostly from how the generated matrix was typed. The wording now says so, and the large rung stays flagged as fitted to the data.
