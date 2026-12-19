# AI agent registry and gate

*One page that says what every AI agent does, what it may touch and whether it has earned that*

**From my work.** I set up an internal platform for AI agents that kept them inside the company's own systems and reported on how each one performed.

## What this does for a revenue team

A company with several AI agents soon cannot answer simple questions about them. Which exist? Who owns each? Which can write to the CRM or send something to a customer? Which were tested? Each agent here declares itself in one file. This build reads those files and the evidence each agent committed, and generates one registry page, a permissions matrix, promotion conditions and run statistics. It also runs a gate in CI that fails when an agent breaks policy.

## In short

- Rule: twelve policy rules are checked against each agent's manifest and its committed evidence. A new violation fails CI with the agent, the rule and the fix. A status is earned only from evidence, so no live run on record means no live status.
- Boundary: the gate cannot see inside an agent. It reads declared approval settings, audit logs and source text, so a writer that skips its own queue is invisible to it.
- Decision for a team: who owns each agent, which violations may be named as known and for how long, and the promotion limits (at most 30% of proposals edited or rejected over at least 20 decisions).
- Result on the synthetic data: the gate checks 8 agents against 12 rules and finds 0 unknown violations and 1 known one. The scores come from a rules baseline, not a live model, and 0 of the 8 agents qualify for live-with-approval because no live run is recorded.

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

The registry, the reports and the charts are regenerated from the manifests and the evidence on every run.

## What it found

- 0 of 8 agents qualify for live-with-approval. No live run is recorded for any of them.
- 7 agents earn assisted on the evidence and 1 earns nothing because it has no scorecard. 1 agent declares a status ahead of what the evidence supports.
- The rules baseline met its declared bar on 3 of 11 measured steps.
- Reviewers edited or rejected 80 of 498 decided proposals, 16.1%. Every reviewer here is simulated, so this describes the baseline and the scripts, not real quality. Four agents have 1 to 4 decisions, so their shares say little.
- The gate's first run found two agents whose live-run caps exceeded the budget in their manifest. Both were fixed at the source.
- A hand-written live scorecard earned live-with-approval until a review found it. The gate now also needs the run record that the live runner writes.

## Limits

- The data is synthetic and the company is invented. Nothing here is a real-world result.
- No live model run is recorded for any agent, and the registry shows the rules baseline only. Baseline scores are not model scores.
- The approval rules are the weakest check: nothing here proves that a write goes through the queue.
- The source scan reads path strings in the syntax tree. A path built from pieces at run time, or an import made through `importlib`, is missed.
- The decisions behind every statistic and behind the assisted condition are made by simulated reviewers.
- Systems in the permissions matrix come from keywords in each tool's declared target. A new wording can land in "Other" until the policy lists it.

## In a real stack

Each agent's manifest, audit log and approval queue would sit with the agent in source control, and the gate would run in CI on every pull request. The registry and permissions matrix would be reviewed by security and finance. Revenue operations would own the registry, with security signing off known violations.

## Run it

```bash
python agents/agent-registry/run.py
python -m pytest agents/agent-registry -q
```

A run rebuilds every output. CI also runs `python agents/agent-registry/check.py`, the gate.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/CHANGELOG.md](notes/CHANGELOG.md), [docs/INCIDENT_TEMPLATE.md](docs/INCIDENT_TEMPLATE.md)
- [REGISTRY.md](REGISTRY.md), [reports/PROMOTION.md](reports/PROMOTION.md), [reports/PERMISSIONS.md](reports/PERMISSIONS.md)
