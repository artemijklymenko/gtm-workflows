# Approval demo

Every outreach draft is a proposal with risk high. These four show the gate. The rest stay pending for a person.

- Self approval is refused: cannot approve P-0001: outreach_agent proposed it and the policy forbids self approval
- P-0001 approved by sdr_lead and written to the outbox stand-in. Status executed.
- P-0004 rejected by sdr_lead. Nothing was written. Status rejected.
- P-0005 edited then approved by sdr_lead. The edited text was written. Status executed. The edit is on the proposal as an old and a new fingerprint.
- P-0008 approved, then its file was changed. Execute refused: cannot execute P-0008: the file changed after approval (fingerprint mismatch). The file was put back, and the proposal is still approved and unwritten.

Proposals still pending a person: 61.

Audit lines for these steps are in `out/audit.jsonl` (events approved, rejected, edited_and_approved, executed, execute_refused).
