# Security

## What belongs in this repository

Synthetic data only. The company, its customers, reps and prices are invented, and every name is generated. No customer data, no personal data and no credentials belong here. If a file appears to hold real data, treat it as a mistake and report it as described below.

`tools/check_repo.py` scans every tracked file for key-shaped strings and fails CI when it finds one. The scan is a safety net. It does not replace care.

## Real names

The same check script fails CI when a text file names a real company or product. The list of names is stored as salted hashes in `tools/names_hashes.json`, so the names are not written anywhere in the repo. The script hashes each word of each line and compares. A name is allowed in a given place only when `tools/check_repo_allow.txt` has a line for that check and path pattern, with a reason. The allowed places are few: the one build that ran in a CRM test account and the pages that describe it, the live model's configuration and requirements files, the live-run workflows that read the provider's key, and the front page's profile link. A new exception needs a stated reason in a pull request.

## Secrets

Secrets live in repository secrets and are read from the environment. They are never written to a file, a log or a report. The builds that call an outside service read the key from an environment variable, scrub it from error text, and do nothing when it is missing.

## The workflows that can reach outside services

Normal CI (`tests.yml`) has read-only access to the repository, needs no secret and contacts no service. Three other workflows can reach one, and each has guards.

**`hubspot-sandbox.yml`** writes to a CRM developer test account.
- It starts only from the `hubspot-sandbox` branch, on a push that touches the build's `hubspot/` folder or on a manual run. The job also refuses any other ref, so a push to `integration` or `main` never starts it.
- It needs two repository secrets, the CRM token and the portal id. The scripts abort unless the account id equals the portal id secret and the account type is exactly `DEVELOPER_TEST`. Nothing in a setting, an argument or a variable changes that second condition.
- The steps it runs are listed in `workflows/quote-approval-routing/hubspot/run_request.yaml`.
- Runs do not overlap, and a running job is not cancelled half way.
- It can push result files back to the same branch, which is why it has write access to repository contents.

**`ai-live-run.yml`** runs the live model step of `agents/ai-account-scoring` once.
- It runs only on the `integration` branch. It does nothing unless `agents/ai-account-scoring/live/run_request.yaml` contains `run: true` and the model key secret exists. Without that line the job ends after its first step, and nothing is installed or called.
- It sends synthetic accounts only: the 23 accounts in the evaluation set. No CRM export and no contact details.
- The run has a cap of 46 requests, 3,000 output tokens a call and a 60 second timeout. It stops at the first authentication or permission error.
- The key is read from the environment only. It is never printed or logged, and error text is scrubbed of it before it is stored.
- Results go to a results folder and are committed back to the branch. The step also writes nothing to any CRM, review queue or audit log.

**`agents-live-run.yml`** runs the live model step of one agent build under `agents/`.
- It starts only by hand, with the build folder as its one input. It checks that the value looks like `agents/<name>` or `workflows/<name>`, and it runs only on the `integration` or `main` branch.
- It does nothing unless that build's `live/run_request.yaml` has a line `run: true` and the model key secret exists. Every agent is committed with `run: false`, so the job ends after its first step, and nothing is installed or called.
- It runs the build's labelled eval set through a live model and sends synthetic cases only. The call cap, the output token cap and the timeout come from the build's `live/live_config.yaml`. The kit stops the run at the cap, and stops at once on an authentication error.
- The key is read from the environment only. It is scrubbed from recordings, result files, log entries and error text.
- Results go to the build's `live/results/` folder, and only that folder is committed back to the branch. This is why the job has write access to repository contents. Runs do not overlap.
- No agent has had a live run, so no results exist.
- The job does not inspect what a build sends. A build whose live entry sent real data would defeat the guard, so the entry module of each build is part of its review.

Any further live workflow must follow the same pattern: a branch guard, a request file that must say `run: true`, a cap, and synthetic input only.

## What the agent controls protect against

The agent builds share the controls in `agentkit/` (see its README). They are written to lower specific risks, and not to stop a determined attacker.

They protect against:
- A model write that no person approved. A proposal runs only when it is approved, not expired, not already executed and unchanged since approval. A proposer cannot approve their own proposal.
- A proposal edited after approval, and a proposal run twice.
- A silent edit to the audit log. Each line carries the hash of the one before, and the first broken line is named.
- Untrusted text taken as an instruction, to a degree. Text is cleaned and fenced, instruction-like phrases are flagged, and every extracted fact must quote its source. These lower the risk of prompt injection. They do not remove it. The approval step is what holds.
- A run that spends without limit, through the call and token caps, and a key leaking into a file.
- An agent that breaks the written policy. The registry gate checks each agent's manifest and evidence in CI.

They do not protect against:
- Anyone who can edit the files. The approval queue is a workflow control, not a security boundary. A person who can edit the queue files and the audit log, and recompute the chain, can approve and hide it. A real system keeps approvals in the CRM or an identity-backed tool.
- A cut tail of the audit log, unless the head hash is kept somewhere else.
- A reworded instruction that the phrase scan does not match.
- A wrong answer that passes the checks. Evals show how an agent does on the cases it was given, and nothing more.
- A live entry that sends real data. No guard reads what is sent.

## Reporting a problem

Open an issue in this repository. Say which file and which line, and do not paste a secret or real data into the issue. If a secret has been committed, say so in the issue without quoting it. The owner will rotate it and remove it from the history.
