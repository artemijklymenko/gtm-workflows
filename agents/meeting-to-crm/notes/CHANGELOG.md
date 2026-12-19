# Changelog

- 2026-12-11 Design page written.
- 2026-12-11 Config, build metadata and requirements.
- 2026-12-11 Date reading against the meeting date, with tests.
- 2026-12-11 Generator for notes, meetings, starting CRM, answer key and 70 eval cases.
- 2026-12-11 Note matching, the extract step with prompt and rules baseline, validation and policy, with tests.
- 2026-12-11 CRM stand-in with field history, the pipeline with approval gate, simulated deal owner, hygiene flags and the controls demo, with tests.
- 2026-12-11 Agent manifest with the pass bar, declared before the first eval run.
- 2026-12-11 Eval runner, live wiring with a stub client, isolation tests.
- 2026-12-11 Reports, charts, validation against the answer key and the build regression test.
- 2026-12-11 README, build metadata and documentation tests.
- 2026-12-11 The CRM stand-in refuses close date, amount and seats writes unless a stored proposal approved by a person matches the content, so the gate no longer depends on the caller.
- 2026-12-11 Removed the list of vendor names from the documentation tests and the vendor-name checks from three test files.
- 2026-12-11 Added 15 hand-written eval cases in other words, scored apart from the 70 generated ones, and reworded the results so template scores are not read as accuracy on real notes.
- 2026-12-11 Input-failure tests run on a twelve-meeting copy of the inputs instead of the full set. The suite takes about 17 seconds on a quiet machine, with every assertion kept.
- 2026-12-11 Recorded the findings of the independent review in the README.
- 2026-12-11 Added an isolation test that runs the pipeline in a fresh process and checks which modules load and which files open.
- 2026-12-14 README: added an "In short" section (rule, boundary, decision, result on the synthetic data), pinned by a doc test. No number or code changed.
