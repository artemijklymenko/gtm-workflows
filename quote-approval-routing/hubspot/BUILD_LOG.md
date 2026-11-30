# Build log

One entry per change: what changed, what the run showed, what came next. Failures are kept.

## Step 0: ping

- Changed: added `.github/workflows/hubspot-sandbox.yml`, `client.py` (token read, account check, retries), `run.py` and `run_request.yaml` (`ping` only).
- Safety built in: the first call is GET /account-info/v3/details. The scripts stop unless portal ID is 000000000 and the account type is a developer test account. Writes are refused until that check passes.
- Run: (to fill in)
