# Security

## What belongs in this repository

Synthetic data only. The company, its customers, reps and prices are invented, and every name is generated. No customer data, no personal data and no credentials belong here. If a file appears to hold real data, treat it as a mistake and report it as described below.

`tools/check_repo.py` scans every tracked file for key-shaped strings and fails CI when it finds one. The scan is a safety net. It does not replace care.

## Secrets

Secrets live in repository secrets and are read from the environment. They are never written to a file, a log or a report. The builds that call an outside service read the key from an environment variable, scrub it from error text, and do nothing when it is missing.

## The two workflows that can reach outside services

Normal CI (`tests.yml`) has read-only access to the repository, needs no secret and contacts no service. Two other workflows can reach one, and each has guards.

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

Any further live workflow, such as one for the agent builds, must follow the same pattern: a branch guard, a request file that must say `run: true`, a cap, and synthetic input only.

## Reporting a problem

Open an issue in this repository. Say which file and which line, and do not paste a secret or real data into the issue. If a secret has been committed, say so in the issue without quoting it. The owner will rotate it and remove it from the history.
