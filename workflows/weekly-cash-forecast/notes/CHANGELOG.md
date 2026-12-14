# Changelog

- 2026-12-11 Design page: problem, workflow, rules, acceptance checks, failure handling.
- 2026-12-11 Ledger generator: contracts, invoices, payments, disputes and write-offs with planted payer behaviour and an answer key.
- 2026-12-11 Ledger loader: row validation, quarantine, cut at a Monday, reconciliation.
- 2026-12-11 Forecast: expected dates by methods A, B and C, scheduled instalments, renewal likelihood, four categories.
- 2026-12-11 Backtest: walk-forward over every Monday, error and bias at 1, 4, 8 and 13 weeks, trailing run-rate as a reference.
- 2026-12-11 No-look-ahead tests: altering rows dated on or after a Monday leaves that Monday's forecast unchanged.
- 2026-12-11 Weekly pieces: ageing, top late payers, bridge from last Monday's forecast.
- 2026-12-11 Collections worklist and early warning, with a check against the answer key and churn data.
- 2026-12-11 Cash report, backtest report, three charts and the run command, with an option to report any earlier Monday.
- 2026-12-11 README, build metadata and documentation tests.
- 2026-12-11 Review: invoices above the whole contract value are quarantined.
- 2026-12-11 Review: seed check rebuilds the ledger with four other seeds and tabulates the winners and early-warning counts.
- 2026-12-11 Review: bridge splits collected from written off and states cash received that week.
- 2026-12-11 Review: README states the B and C tie, the seed dependence, the assumed billing frequencies and the circular early-warning check.
- 2026-12-11 Review: tests for recency weighting, history window, flag condition and backtest day boundary; the list of product names removed from the doc test.
