# Runbook: the invoice sync has stopped

Three signals, in the order they usually fire. Thresholds come from `config.yaml`.

## 1. Queue age at or above 120 minutes

Meaning: an invoice that passed the readiness gate is not in finance yet.

Check first:
1. Is the sender worker running? If it is stopped, start it. Nothing else is wrong until it has run once.
2. Is finance reachable? Look at the last calls in the sender log. Refused calls mean an outage on the finance side.
3. Is one item old and the rest fine? Open that item. A rejection reason means a person must fix the payload in finance; it is not redriven.

## 2. Error rate at or above 50% over 60 minutes (at least 4 calls)

Meaning: finance is failing or too slow.

Check first:
1. Refused calls: outage. Wait for finance. Retries back off and the daily redrive picks up what ran out of attempts.
2. Timeouts only: slow period. Do not resend by hand. A timed-out call may have created the invoice; the sender looks it up by key before it sends again.
3. Quiet error rate with a high queue age: nothing is being attempted. Go to signal 1, check 1.

## 3. Reconciliation gap of 1 or more

Meaning: finance and the CRM disagree at the last daily run. This is the check that finds a silent failure.

Check first:
1. Read the finding kind. Missing in a queue: see signals 1 and 2. Missing in no queue: the invoice was deleted or never queued; check the deal's gate result and the send queue.
2. Duplicate: confirm whether finance honors idempotency keys. If it does not, this is the only defense.
3. Amount mismatch or wrong customer: someone edited the invoice in finance. Compare with the deal's quote. Do not overwrite; raise a credit note by hand (not built).
4. Invoice without a deal: created by hand, or for a deal that is not closed won. Ask Finance ops.

## Always

- Rejected items and fix-queue rows have an owner role. The runbook does not clear them.
- Never create an invoice by hand for a deal that has a queue item. It will show as an orphan or a duplicate.
