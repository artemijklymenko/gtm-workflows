# Build log

One entry per change: what changed, what the run showed, what came next. Failures are kept.

## Step 0: ping

- Changed: added `.github/workflows/hubspot-sandbox.yml`, `client.py` (token read, account check, retries), `run.py` and `run_request.yaml` (`ping` only).
- Safety built in: the first call is GET /account-info/v3/details. The scripts stop unless portal ID is 000000000 and the account type is a developer test account. Writes are refused until that check passes.
- Run 1 (46505487623): FAILED before any HubSpot call. `ModuleNotFoundError: No module named 'requests'`. The CI requirements file did not list `requests`. The step env line showed `HUBSPOT_TOKEN:` empty, a first hint that the secret may be missing, but the token check had not run yet.
- Next: add `requests` to requirements.txt and re-run ping.
