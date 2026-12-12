# agentkit: design

## The business problem

1. Seven AI agent builds follow this one. Each has a few steps where a language model makes a judgement.
2. Without a shared layer each build would invent its own model contract, approval step, log and tests.
3. A head of revenue operations needs the same answers from every agent: what may it read, what may it write, who approved it, what did it cost, how often is it right.
4. A model that is wrong, or that has been fed hostile text, must never change a CRM record on its own.
5. This package holds those controls once, so the builds that use it only describe their own steps.

## The workflow on one page

One agent step, as every build runs it.

```mermaid
flowchart LR
  A[Untrusted input] --> B[Guard: clean, fence, flag]
  B --> C[Model step: baseline, replay or live]
  C --> D[Schema check and output scan]
  D -->|invalid| Q[Route to a person]
  D -->|valid| E[Propose action]
  E --> F{Policy}
  F -->|auto| H[Execute write]
  F -->|needs approval| G[Person approves, edits or rejects]
  G -->|approved| H
  G -->|rejected| Z[Stop]
  H --> L[Audit log, hash chain]
  E --> L
  G --> L
  L --> J[Eval harness and scorecard]
```

## Inputs and outputs

Inputs: schemas (plain dicts), prompts, a handlers map for the baseline, a recording file for replay, a config dict for the live client, YAML eval cases, a YAML manifest, a clock.

Outputs: `ModelResult` objects, proposal files (one JSON per proposal), an append-only audit log (JSONL), scorecards (markdown and JSON), live run files under `<build>/live/results/`.

Modules: `schema`, `model`, `guard`, `approval`, `audit`, `evals`, `manifest`, `live`, `clock`, `paths`. Each does one job and reads in about two minutes. Only `pyyaml` is needed at run time. The provider's SDK is imported lazily, only inside `LiveClient`, and only a live run needs it.

## Rules and defaults

| Rule | Default | Reason |
| --- | --- | --- |
| Baseline is the default back end | on | Tests and CI never need a key. The baseline is scored like the live model, so it is a real comparison point. |
| Request hash | sha256 of step, system, user, schema, model id (canonical JSON) | Replay finds a recording only when nothing in the request changed. |
| Live call cap | from config, hard stop | A loop or a retry storm must not spend without limit. Every request counts, retries included. |
| Output token cap per run | from config, hard stop | Same reason, for cost. |
| Transient retry | one retry on timeout, connection error, 429, 5xx | A second try fixes most blips. More hides outages. |
| Auth error | stop the run at once | Retrying a bad key cannot work and may lock the key. |
| Invalid output | one retry with the validation error appended, then a typed failure (`data` is `None`, `failure` is set) | The caller sends it to a person. The kit never guesses a value. |
| Key handling | never stored in a file, log or exception text. Key-shaped text is scrubbed everywhere | A recording is committed to the repo. |
| Model id | in each build's live config file only, never in code | A model change must be a config change that shows in review. |
| Self approval | refused | The person who proposes must not be the person who approves. |
| Proposal expiry | 7 days against the clock | An old approval is stale. The facts it relied on have moved. |
| Fingerprint | sha256 of action, target, payload. Checked again at execute | A file edited after approval is refused. |
| Audit entry | carries the hash of the previous entry | An edited, deleted or reordered line breaks the chain. |
| Time | `FixedClock` passed in, never the wall clock | Runs are repeatable byte for byte. |
| Manifest | every write tool needs approval `required` or `auto-logged`. High risk needs `required` on every write tool. | The registry can then trust a manifest without reading the code. |

Choices made without anyone to ask (the brief left them open):

- Result shape: a failed model step returns `ModelResult(data=None, failure=<code>, errors=[...])`. It does not raise, so one bad record does not stop a batch. Cap, auth and fatal errors do raise, because the whole run must stop.
- A transient error that is still there after the one retry fails that step (`failure` is `unavailable`) and the run goes on, because the call cap bounds the cost. Auth errors and other non-transient errors stop the run.
- A proposal with the same fingerprint as one still pending or approved returns that proposal. No duplicate is created.
- `execute` also looks for an approval event for that proposal and fingerprint in the audit log. A status edited by hand to `approved` is refused.
- The writer given to `execute` receives the proposal dict and should be safe to run twice, keyed on the proposal id. A crash between the write and the status change cannot be undone by the kit.
- Eval `expect` is a dict (or a list of dicts) with a `grader` key. A case passes when every check passes.
- `scorecard` takes the pass bar as an argument and stores it in the result, so the bar is fixed before the run. A step with no cases fails its bar.
- `live_entry(client)` returns `{"scorecard": <scorecard dict>, "notes": <text>}`. `run_live` writes the files. It also writes `scorecard.json` next to `scorecard.md`, so a build can show a recorded live scorecard next to the baseline.
- The entry module named in `live_config.yaml` is imported with the build folder first on `sys.path`.
- `execute` also refuses when the audit chain does not verify, and when the audit log already shows the proposal as executed.
- `approve` also refuses the person the audit log shows as proposer, and `execute` refuses a proposal older than the policy allows from the time the log recorded, because neither the proposer nor the expiry is in the fingerprint.
- An eval expectation that asks for nothing (no `value`, empty `values`) is refused when the cases load, because it would pass every output.
- The manifest also rejects a low risk tier that has a write tool, a purpose of more than one sentence, and a path listed as both read and never read.
- `guard.scan_output` runs the instruction-phrase check over every string in a model answer. Builds block on any hit.
- `paths.repo_root()` walks up to `data/out/accounts.csv`, as the conventions ask.

## What working means (acceptance checks)

1. The schema validator accepts valid data and reports a path for every error. It handles object, required, string, number, integer, boolean, array, enum and nullable. A boolean is not a number.
2. The baseline back end returns handler output for a step, fails clearly for a step with no handler, and returns a typed failure for output that breaks the schema.
3. The replay back end returns the recorded answer for a request hash and raises an error naming the step on a miss.
4. The live client, run against a stub, never makes more calls than the cap and never spends past the token cap.
5. The live client retries once on a transient error and stops at once on an auth error or any other error.
6. The live client retries once on invalid JSON with the error appended, then returns a typed failure.
7. The key never appears in a recording, a summary, a scorecard or any exception text.
8. Every request and response the live client makes is written to the recording, and replay reads it back.
9. Guard functions clean, fence, flag, ground and redact as documented, including hostile and odd input.
10. A proposal cannot be executed unless approved, unexpired, not already executed and unchanged since approval.
11. Every refused transition raises `ApprovalError` with a reason. A tampered file, a bad id and a malformed file are all refused.
12. Self approval is refused by default. Auto actions are applied without a person and still logged.
13. Every state change is in the audit log.
14. `audit.verify` reports the first broken link after an edit, a deletion or a reorder, and OK on an untouched log.
15. Each grader passes and fails on the right cases. A failing step function is a failed case, not a crash, unless it is a run stop.
16. `scorecard` gives totals by step and tag and a pass or fail against the declared bar. The comparison file says so when no live recording exists.
17. Manifest validation enforces the rules above and names every problem at once.
18. `run_live` does nothing without `run: true`, and nothing without the key. It writes no file in those cases.
19. The minimal example runs end to end and its output is identical on a second run.
20. The README usage example runs as a test.
21. No test makes a network call, and no module imports the provider's SDK at import time.

## When an input is missing, late, duplicated or malformed

- Missing recording file: `ReplayClient` raises `ReplayError` that names the path. An empty file is valid and every lookup misses.
- Malformed recording line: skipped with a count, and the count is shown in the error on a miss.
- Missing, empty or unreadable proposal file: `ApprovalError`, never a traceback from `json`.
- Duplicate proposal: the existing one is returned. Duplicate recording lines: the last valid one wins.
- Late approval: past expiry the proposal becomes `expired` and cannot be executed.
- Malformed audit line: `verify` reports it as the first broken link.
- Missing audit file: `verify` reports not OK. An empty file is OK.
- Malformed eval YAML, an unknown grader, a duplicate case id, a missing field: `EvalError` that names the case.
- Malformed manifest: one `ManifestError` that lists every problem.
- Missing or false run request, or no key: `run_live` prints one line and writes nothing.
- Entry module missing or without `live_entry`: a clear error, and `run_summary.json` records the stop reason.

## What is left out, and why

- Real authentication and authorisation for approvals. This is a workflow control. Anyone who can edit the files can approve. A real system keeps approvals in the CRM or an identity-backed tool.
- Tail truncation of the audit log, a line appended with a correct hash and a full rewrite are not detectable from the chain alone. `verify` accepts an expected head hash for a build that stores one elsewhere. `execute` does not take one.
- Two people acting on one proposal at the same moment (`approve`, `reject`, `execute`). Only `propose` and the audit append take a lock. A writer is expected to be safe to run twice.
- Streaming, tool use and images in the model contract. The agents here need one JSON answer per step.
- Cost in currency. Prices change. Tokens are counted and capped.
- Prompt injection defence beyond cleaning, fencing and flagging. Those lower the risk and do not remove it. The approval step is the real control.
- A UI. Approvals are files and a few function calls.
