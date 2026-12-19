# Design: one page that says what every agent does, what it may touch and whether it has earned that

## The business problem

1. A company with more than a handful of AI agents cannot say which exist, who owns each, which can write to the CRM or send to a customer, or which were ever tested.
2. Agents are built by different teams with different rules, so the answers sit in different places.
3. Each agent declares itself in one standard file (`agent.yaml`). This build reads those files and the evidence each agent left behind.
4. It generates one registry, a permissions matrix, promotion conditions and run statistics from that, and a gate that fails CI when an agent breaks policy.
5. Nothing in the registry is typed by hand. A page that is typed by hand drifts from the agents within a month.

## The workflow on one page

```mermaid
flowchart TD
  A[agents/*/agent.yaml] --> B[Load and validate manifest]
  B --> C[Collect evidence per agent]
  C1[Scorecard JSON or markdown] --> C
  C2[Audit logs and approval queues] --> C
  C3[Source scan and prompt files] --> C
  C4[live/results if present] --> C
  C --> D[Gate: policy.yaml rules]
  D -->|violation not in known_violations| X[Exit non-zero with agent, rule, fix]
  D -->|clean or known| E[Registry and out/registry.json]
  C --> F[Run statistics]
  C --> G[Permissions matrix]
  C --> H[Promotion conditions]
  E --> R[REGISTRY.md and reports]
  F --> R
  G --> R
  H --> R
```

## Inputs and outputs

Inputs, all found by looking in each agent folder and never by agent name:

| Input | Where it is found | If it is missing |
| --- | --- | --- |
| Manifest | `agents/*/agent.yaml` | The agent is listed with the manifest problems and one gate violation |
| Scorecard | the manifest `scorecard_path` with a `.json` suffix, else any `*scorecard*.json` under `out/` or `reports/`, else the markdown table at `scorecard_path` | Shown as "no scorecard", not a crash |
| Audit logs | every `*.jsonl` under `out/` whose path contains `audit` | Shown as "no audit log" |
| Approval queue | every `P-*.json` under `out/` and any `proposals.jsonl` | Shown as "no queue" |
| Live results | `live/results/scorecard.json` | Shown as "no live run recorded" |
| Model configured | `live/live_config.yaml` has a non-empty `model` key. Only yes or no is shown, never the value | Shown as "no live config" |
| Last run date | `as_of` in the agent `config.yaml`, else `facts_as_of` in the live config | Shown as "not recorded" |

Outputs: `REGISTRY.md`, `out/registry.json`, `reports/PROMOTION.md`, `reports/PERMISSIONS.md`, `reports/RUN_STATS.md`, three charts in `reports/charts/`, and the gate result on the command line.

## The rules and their defaults

All in `policy.yaml`, each with a reason. The gate reads them from there.

| Rule id | What it requires | Why |
| --- | --- | --- |
| `manifest-valid` | The manifest loads and validates (owner role, purpose, risk tier, model steps, tools, budget, eval set, pass bar) | Without a declaration there is nothing to govern |
| `eval-declared` | An eval case file, a pass bar and a scorecard path are declared. If a scorecard carries its own bar, it equals the declared one | A bar changed after the results are in is not a bar |
| `write-approval` | Every write tool is `required` or `auto-logged` | A write with no approval setting is a write nobody decided on |
| `high-tier-approval` | A high tier agent has `required` on every write | The most damaging agents get a person on every write |
| `budget-set` | Calls and output tokens per run are set. A live config cap may not exceed the manifest budget | A run needs a ceiling, and the two ceilings must agree |
| `never-read-declared` | `data_never_read` names the eval folder and the answer folder if one exists | The declaration is what a reviewer reads |
| `no-forbidden-reads` | No run-time module names an `answer` or eval folder. Modules that generate inputs, validate, score evals or report accuracy are exempt (name patterns in the policy) | An agent that reads its own answers scores itself |
| `status-live` | `live-with-approval` only with a recorded live scorecard that meets the declared bar | No live evidence, no live status |
| `status-assisted` | `assisted` or `live-with-approval` only when the run shows people deciding proposals | A queue that was never used is not a control |
| `status-evidence` | Any declared status needs a recorded baseline scorecard. `assisted` and above also need adversarial cases in the scorecard | Shadow means outputs were scored against a bar. A status with no scorecard behind it is a claim |
| `prompts-fenced` | Each model step has a prompt file. The code references the fence function and never builds a model request from an f-string or a `+` join | Untrusted text goes inside a fence |
| `audit-chain` | Every audit log from a shared-library agent verifies end to end | Tamper evidence is only worth something if it is checked |

`policy.yaml` is this build's config file. An agent that does not use the shared library (found by its imports) is marked "own controls" in the registry. The audit chain rule applies only to logs that carry a hash chain.

## What "working" means (acceptance checks)

1. Every `agents/*/agent.yaml` is found, and an agent without one is listed rather than skipped.
2. The registry has one row per agent, generated from manifests and evidence. A test regenerates it and compares it with the committed files.
3. The gate exits 0 on the repository as committed (violations only if named in `known_violations`) and non-zero on a fixture that breaks any single rule, naming the agent, the rule and the fix.
4. A fixture with a write tool and no approval is rejected with the manifest message.
5. A fixture whose code reads an `answer` folder is rejected. A fixture that only mentions the word in a comment or a step name is not.
6. A scorecard below its bar on an agent that claims `live-with-approval` is rejected.
7. With no live results recorded, no agent qualifies for the top status, and the promotion page shows that as a result.
8. The permissions matrix agrees with the manifests cell by cell, checked by a test.
9. Statistics equal the counts of events in the audit logs, checked by a second counting method on the raw lines.
10. An agent with no scorecard, no audit log or no queue is reported as missing evidence and nothing crashes.
11. No model id, provider name or first person appears in any generated file.
12. The whole test suite runs in under 30 seconds.

## Missing, late, duplicated or malformed input

| Case | Behaviour |
| --- | --- |
| Manifest absent or invalid | One gate violation per problem, the agent still appears in the registry |
| Scorecard JSON unreadable | Treated as missing, with the reason shown |
| Audit line not JSON | The log is reported as unreadable and counted as a chain failure |
| Queue file not JSON or missing keys | Skipped and counted as unreadable |
| Same proposal id in two folders | Counted once per folder, since demo runs and full runs are separate queues |
| Python file with a syntax error | Reported as an unscannable file, which is a violation, never silently passed |
| Live config absent | Model configured: no |

## Left out, and why

- No call to a model and no network. This build governs the agents that have model steps.
- No check that an agent does only what its manifest says. The scan finds forbidden folder reads and unfenced prompts. It cannot prove the rest, and the page says so.
- No cost in money. Budgets are calls and tokens per run, which is what the manifests declare.
- No user interface. Markdown and JSON are what a reviewer and CI both read.
- The step to cut is reported in the README after the evidence is in.
