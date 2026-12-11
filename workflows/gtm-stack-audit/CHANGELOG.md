# Changelog

- 2026-12-11 Design page written before any code.
- 2026-12-11 Config, build metadata and shared helpers added.
- 2026-12-11 Input generator with its own seed: 22 tools, contracts, 54 users, seats, monthly usage, capability matrix, three tool requests, and the answer key.
- 2026-12-11 Loader with quarantine: bad rows go to a list with a reason, missing or empty files stop with one line.
- 2026-12-11 Cost and usage per tool: one definition of an active seat, seat classes, trend.
- 2026-12-11 Renewal calendar: notice deadline, act-by date, four statuses, saving date that moves to the next renewal after a missed notice.
- 2026-12-11 Seat right-sizing at renewal with headroom, seat floor and uplift, and the in-year share of a saving.
- 2026-12-11 Capability overlap: weighted cover in both directions, plain-count comparator, retire rule, second implementation for checking.
- 2026-12-11 Data-flow risks and the consolidation plan: quick, medium and large rungs, savings as ranges dated at renewal, effort and risk rules.
- 2026-12-11 Tool request rubric and scorer with three generated requests.
- 2026-12-11 Planted a quarterly user (a real false alarm of the two-month rule) and a light user who made no key action, so the validation reports a miss.
- 2026-12-11 Pipeline, charts, memo, validation report and the single run command. Tests for the end-to-end run, determinism, answer-key isolation and failure inputs.
- 2026-12-11 Warning for more seats assigned than bought. Tools with no valid contract are kept out of costing and the plan.
- 2026-12-11 README, doc tests, build metadata with the headline result, and dated amendments to the design page.
- 2026-12-11 Review: removed the list of real vendor names from the doc tests
- 2026-12-11 Review: seats idle for two months but used within four are called quiet and are no longer cut. Numbers, memo, validation and README regenerated
- 2026-12-11 Review: a usage export cut off before the last month stops the run, and absurd contract prices, seat counts and notice periods are quarantined
- 2026-12-11 Review: tests for the protected-tool guard in pair choice and for who moves when a tool is retired
