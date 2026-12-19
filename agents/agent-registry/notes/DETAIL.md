The full write-up behind the build's page: method, worked examples and every result.

## What this does for a revenue team

A company with several AI agents soon cannot answer simple questions about them. Which exist? Who owns each? Which can write to the CRM or send something to a customer? Which were tested? Each agent here declares itself in one file, `agent.yaml`. This build reads those files and the evidence each agent committed, and generates the registry, a permissions matrix, promotion conditions and run statistics. It also runs a gate in CI that fails when an agent breaks policy. Revenue Operations gets one page. Security gets a list of what each agent may write and who approves it. Finance gets the budget each agent runs under.

## The workflow on one page

```mermaid
flowchart TD
  A[agent.yaml of each agent] --> B[Validate the manifest]
  B --> C[Collect evidence]
  C1[Scorecards] --> C
  C2[Audit logs and approval queues] --> C
  C3[Source scan and prompt files] --> C
  C4[Live results] --> C
  C --> D[Gate against policy.yaml]
  D -->|new violation| X[Exit 1: agent, rule, fix]
  D -->|clean or named in known_violations| E[Generate the files]
  E --> F[REGISTRY.md and registry.json]
  E --> G[PROMOTION, PERMISSIONS, RUN_STATS]
  E --> H[Three charts]
```

## See it run

One registry row, copied from [REGISTRY.md](../REGISTRY.md). The agent is read from its manifest, its scorecard and its run config.

```text
| [knowledge-assistant](../knowledge-assistant/) | Answer product questions only from the current documents with a citation for every sentence, and draft a weekly sales note that goes out only after an editor approves it. | Head of Revenue Operations | shadow | medium | answer, write_note | search_documents, read_shared_data, answer_in_chat | send_weekly_note (required), send_gap_digest (required) | 500 calls, 120000 output tokens | fail: 66.3% against 85.0% | none recorded, model configured | 2026-11-30 |
```

The gate rejecting a fixture agent that declares a write tool with no approval. The fixture is built by the tests in `tests/test_gate_rules.py`.

```text
fixture-agent: write-approval: tool add_note: a write tool needs approval 'required' or 'auto-logged'. Fix: Set approval to 'required' or 'auto-logged' on the write tool.
```

The command exits with code 1 and prints `VIOLATION:` before that line.

## Results on the test data

The data is synthetic and the company is invented. The agents are the eight builds in this repository.

- The gate reads 8 agents against 12 rules. It finds 0 unknown violations and 1 known one: ai-account-scoring declares shadow and names a scorecard that is not committed.
- 0 of 8 agents qualify for live-with-approval. No live run is recorded for any of them, and the promotion page shows that as the result.
- 7 agents earn assisted on the evidence and 1 earn nothing: it has no scorecard. 1 agent declares a status ahead of what the evidence supports.
- The rules baseline met its declared bar on 3 of 11 measured steps.
- Reviewers edited or rejected 80 of 498 decided proposals, 16.1%. Every reviewer in these builds is simulated and follows scripted inputs, so this describes the baseline and the scripts, not real quality. The share runs from 0% to 50%, and four agents have 1 to 4 decisions, so those shares say little.
- One agent, account scoring, has its own controls and not the shared library. It has no scorecard, audit log or approval queue committed, and the registry lists each as missing evidence.

![Baseline result against the declared bar, per step](../reports/charts/baseline_vs_bar.png)

![Proposals by outcome per agent](../reports/charts/proposals_by_outcome.png)

![Agents by risk tier and status](../reports/charts/agents_by_tier_and_status.png)

## How the parts work

| Part | What it does | Where |
| --- | --- | --- |
| Policy | Twelve rules, each with a reason, and the named known violations | `policy.yaml` |
| Evidence | Finds scorecards, audit logs, queue files, live results and run dates by folder convention | `agentreg/evidence.py` |
| Source scan | Syntax tree scan for forbidden folder reads, fence use and requests built by joining strings | `agentreg/scan.py` |
| Gate | Checks each agent against the rules and prints agent, rule and fix | `agentreg/gate.py`, `check.py` |
| Registry | One record per agent, and the markdown page | `agentreg/registry.py`, `REGISTRY.md` |
| Promotion | Conditions for each status, met or not, from evidence | `agentreg/promotion.py`, `reports/PROMOTION.md` |
| Statistics | Proposals, approvals, edits, rejections, expiries and automatic writes from the audit logs | `agentreg/stats.py`, `reports/RUN_STATS.md` |
| Permissions | Agents against systems, with the approval type of each write | `agentreg/permissions.py`, `reports/PERMISSIONS.md` |
| Incident template | What to record when an agent goes wrong, with one worked example | `docs/INCIDENT_TEMPLATE.md` |

## Run it

```bash
pip install -r agents/agent-registry/requirements.txt
python agents/agent-registry/run.py          # rewrites the registry, the reports and the charts
python agents/agent-registry/check.py        # the gate, as CI runs it
python -m pytest agents/agent-registry -q
```

See also the [glossary](../../../docs/GLOSSARY.md), [running notes](../../../docs/RUNNING.md) and the [company](../../../company/README.md).

## When it stops working

| Input or output | How the build notices | What it does | What a person checks first |
| --- | --- | --- | --- |
| Manifest missing or invalid | The manifest loader lists the problems | One gate violation per problem. The agent is still in the registry | The list, in order |
| Scorecard missing or unreadable | No file parses | Shown as "no scorecard". The agent earns no status | Whether the run wrote it |
| Scorecard bar differs from the declared bar | Compared on overall, by step and by tag | Gate violation `eval-declared` | Who changed the bar and when |
| Audit log edited | The hash chain fails | Gate violation `audit-chain` | The log in version control |
| Audit line not JSON | The line fails to parse | The log is reported as unreadable | The writer of that log |
| Queue file malformed | Required keys are absent | Counted as unreadable and left out | The file named by the run |
| Source file does not parse | The syntax tree fails | Gate violation `no-forbidden-reads` | The file named in the message |
| No agent found | The list of agents is empty | `check.py` exits 2 | The `--root` argument |

## The step to cut

The `never-read-declared` rule. All 8 agents declare their never-read folders, so it found 0 real cases, and it fails only a fixture built to break it. The scan in `no-forbidden-reads` reads the code, which is the evidence. The declaration adds a line a reviewer can read, nothing more. Keep it only if reviewers use the manifest and not the scan result.

### What the gate checks from evidence and what it takes on trust

| Rule | Checked against | Can a manifest that lies get past it |
| --- | --- | --- |
| `no-forbidden-reads` | The source text of the run-time modules, following imports | Only by building a path at run time or reading outside the folder |
| `audit-chain` | The hash chain of each committed log | Only by rewriting the whole log from the edit onward |
| `status-assisted` | Decisions recorded in the audit log, else queue files | A log written by hand passes if its chain is valid |
| `status-live` | A live scorecard, the run record beside it and the declared bar | A scorecard and a run record written by hand together |
| `status-evidence` | The committed scorecard and its tags | A scorecard written by hand |
| `eval-declared` | The bar stored in the scorecard against the declared bar | Declaring a different bar and rescoring, since no history is read |
| `budget-set` | The live config caps against the manifest | A manifest that matches a config nobody uses |
| `prompts-fenced` | A prompt file per step, a fence name in the code, no joined request | A fence function that does not fence |
| `write-approval`, `high-tier-approval` | The declared approval setting only | Yes. An agent that declares `required` and writes directly passes |
| `never-read-declared`, `manifest-valid` | The declaration only | Not applicable, they check that it exists |

The approval rules are the weakest: nothing here proves that a write goes through the queue. That is for the agent's own tests, and a gate on the code path would be a different build.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run is recorded for any agent, and the registry shows the rules baseline only. Baseline scores are not model scores.
- The gate cannot see inside an agent. It reads the declared approval settings, the audit logs and the source text. A writer that skips its own queue is invisible to it.
- The source scan reads path strings in the syntax tree. A path built from pieces at run time is missed. `run.py` and modules that generate inputs, validate or report accuracy may name the answer and eval folders, because that is their job, until a run-time module imports one of them. Then it is scanned too. An import made through `importlib` is missed.
- Systems in the permissions matrix come from keywords in each tool's declared target. A new wording can land in "Other" until the policy lists it.
- The decisions behind every statistic and behind the assisted condition are made by simulated reviewers. The page that shows them says so.
- Statistics include the demo logs kept in an agent folder, and call counts exist only where an agent wrote a run summary.

## Decisions a team would need to make

1. Who owns each agent, and whether the owner role in the manifest is a person or a team.
2. Which violations may be named in `known_violations`, who signs them off and when they expire.
3. The promotion limits: at most 30% of proposals edited or rejected, over at least 20 decisions.
4. Whether `assisted` should need more than one decided proposal. Today the gate asks for one.
   On the promotion page, `shadow` and `assisted` mean what the evidence supports today, and the gate now fails a declared status that has no scorecard behind it.
5. Whether a live cap above the manifest budget is a violation or the manifest budget should follow the live cap.
6. Which systems count as separate columns in the permissions matrix.
7. Whether the gate should run on every pull request or only on changes under `agents/`.

## What broke while building it

- The gate's first run on the real agents found two agents whose live-run caps exceeded the budget declared in their manifest: one allowed more output tokens per run, the other more calls. Both were corrected at the source, in those agents, and the two entries were removed from `known_violations`.
- A separate review mutated the gate rule by rule. Every rule had a failing test, but five finer behaviours had none: the step and tag parts of the bar comparison, the queue fallback for decisions, `%` joined requests, nested forbidden paths, and a live verdict that fails while its checks pass. Tests were added.
- The same review found that a hand-written live scorecard earned `live-with-approval`. The gate now also needs the run record that the live runner writes and the declared bar.
- The review planted a read of the answer folder in a module imported by the pipeline and found it exempt by name. The scan now follows imports from run-time modules into exempt ones.
- Three agents had been declared ahead of their evidence with the gate silent. Two of them were the already fixed budget cases. The third has no committed scorecard, which led to a twelfth rule, `status-evidence`, and one named known violation.
- A test spelled out provider names, and a report called edited proposals "wrong" without saying the reviewers are simulated. Both were removed.
