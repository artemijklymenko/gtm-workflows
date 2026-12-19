# How this is made

One page on how the repository is put together, how a build is made, how the AI agents are kept in check, and how data and keys are handled.

## What is where

| Folder | What lives there |
| --- | --- |
| `workflows/` | One folder per automation or planning model. The rules are code and config, with no model step. |
| `agents/` | One folder per build with an AI step, plus the registry that checks the others. One of them, outbound org maps, also carries its play as a workflow built in n8n. |
| `agentkit/` | The controls every agent build shares. A library, not a build. |
| `company/` | The invented company, Nethbrook. |
| `data/` | 13 synthetic tables about that company and the generator that makes them. |
| `docs/` | This page, the [running guide](RUNNING.md), the [catalogue](CATALOGUE.md), the [map](MAP.md) and the [glossary](GLOSSARY.md). |
| `tools/` | The scripts that generate the catalogue and check the repo. |

Every build uses the same accounts, reps, deals and customers, so the builds agree with each other. The plan, the quotas, the commission statements and the forecast all count the same reps and the same deals.

## What is in a build folder

| Item | What it is |
| --- | --- |
| `README.md` | The page to read, under 900 words: what the build does for a revenue team, the rule in short, the workflow on one page, what it found, its limits and where it would live in a real stack. |
| `DESIGN.md` | The thinking, written before the code: the problem, the rules and their reasons, what was cut. |
| `notes/` | The longer detail behind the page, the change log, and for most builds a validation page that compares the result with what was planted in the data. |
| `build.yaml` | A small card: title, question, result, how to run and test. The catalogue, the front page list and the CI jobs are generated from these. |
| `config.yaml` | The thresholds and rules, kept out of the code. |
| `run.py` | Runs the build. One command rebuilds every output. |
| `reports/` | What a run writes for people: findings, memos, charts. |
| `out/` | What a run writes per record: cards, briefs, queues, exports. |
| `tests/` | The tests. |

An agent build adds `agent.yaml` (what the agent may read, write and spend, and what needs approval), `prompts/`, `evals/` (the labelled cases it is scored on) and `live/` (settings for a real model run, switched off).

## How a build is made

1. **A design page first.** The problem, the workflow on one page, the rules and their reasons, and what "working" means.
2. **The build**, in small changes, each with a line in the build's change log.
3. **An independent review.** A second session that did not see the build being made tries to break it: it removes a check to see whether a test notices, feeds bad input, and traces every number on the page back to a file.
4. **What the review found is written up**, in the build's detail notes under "What broke while building it", with the main points on the page.
5. **Checks.** Every build's tests and run command, then a comparison of the rebuilt files with the committed ones. A report that does not rebuild identically fails.

Behaviours were planted in the shared data on purpose and listed in `data/PLANTED_PATTERNS.md`. A build is compared with that list after it runs. Where a threshold was set after the list had been read, the build's validation page says so.

### Where the repository falls short of this

- **Seven builds are older than the rest.** Quote approval routing, forecast and pipeline, customer health and solution priority, segment coverage, deal to invoice, buying-signal routing and AI account scoring were made between 30 November and 6 December 2026 and corrected over several rounds, so their change logs and detail notes are long.
- **The other sixteen builds and the agent controls kit were each made in one pass** on 11 and 12 December 2026: a design page, the build, one independent review and its fixes.
- **The independent review is a second AI agent session.** No person from finance, sales or legal has reviewed any build.
- **The work has one author.**

## How the AI agents are kept in check

An agent here is ordinary, tested code with a few marked steps where a language model makes a judgement. The model never writes to a system on its own.

```mermaid
flowchart LR
    I["Untrusted input"] --> G["Clean, fence, flag"]
    G --> M["Model step<br/>rules baseline or live model"]
    M --> V["Validate: schema, quote check, rules"]
    V -->|"invalid"| P["Route to a person"]
    V -->|"valid"| R["Proposal"]
    R -->|"low risk, listed in agent.yaml"| W["Write, logged"]
    R -->|"needs approval"| Q["Approval queue: person decides"]
    Q -->|"approved or edited"| W
    Q -->|"rejected or expired"| X["Stop"]
    W --> L["Audit log"]
```

Every agent imports the same controls from [`agentkit/`](../agentkit/README.md). The [agent registry](../agents/agent-registry/) reads what each agent declares in its `agent.yaml` and what each run left behind, and fails CI when an agent breaks the written policy.

Both back ends are scored on the same eval cases, so a model has to beat the rules baseline to earn its cost. **No agent has had a live model run.** Every score in the repo is a baseline score, and the pages say so.

The controls protect against:

- A model write that no person approved, a proposal edited after approval, and a proposal run twice.
- A silent edit to the audit log. Each line carries the hash of the one before.
- Untrusted text taken as an instruction, to a degree. This lowers the risk of prompt injection and does not remove it. The approval step is what holds.
- A run that spends without limit, and a key leaking into a file.

They do not protect against:

- Anyone who can edit the files. The approval queue is a workflow control, not a security boundary. A real system keeps approvals in the CRM or an identity-backed tool.
- A wrong answer that passes the checks. Evals show how an agent does on the cases it was given, and nothing more.
- A live run that sends real data. No guard reads what is sent.

## Data, keys and names

- **Synthetic data only.** The company, its customers, reps and prices are invented, and every name is generated. No customer data and no personal data.
- **No keys in files.** A key is read from the environment, scrubbed from error text, and the build does nothing when it is missing. A repo check fails CI on a key-shaped string.
- **No real company or product names**, apart from a short allow list with a reason for each entry. The check for this runs on the author's machine against a private word list that is not in the repository. CI does not have the list, so it prints one line and skips that check.
- **Normal CI contacts no outside service and needs no secret.** Three other workflows can reach one. Two can call a live model: each starts only by hand or from a named branch, does nothing unless a request file says `run: true` and the key exists, sends synthetic cases only, and has a cap on calls and tokens. The third writes test records to a CRM developer test account and refuses any other kind of account.

## Checks

`make check` runs what CI runs besides the tests: links, wording, key-shaped strings, the layout of each build folder, the catalogue against the `build.yaml` files, and lint. `make test` runs every test set, and `make run` rebuilds every output. Commands for one build are in the [running guide](RUNNING.md).
