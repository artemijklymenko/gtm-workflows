# One set of controls so an AI agent never writes to the CRM unchecked

## What this does for a revenue team

Seven agent builds in this repository each ask a language model to make a judgement: qualify a lead, read a contract, update a record. A revenue operations lead needs the same answers about every one of them. What may it read? What may it write? Who approved the write? How often is it right? This library is the shared layer that answers those questions in code. It gives every agent the same model contract, the same cleaning of untrusted text, the same approval queue, the same tamper-evident log and the same test harness. Sales and Finance get a record of who approved what. Security gets a manifest per agent. Operations gets a scorecard.

## The workflow on one page

One agent step, as every build runs it.

```mermaid
flowchart LR
  A[Untrusted input] --> B[Guard: clean, fence, flag]
  B --> C[Model step]
  C --> D[Schema check and output scan]
  D -->|invalid or flagged| Q[Route to a person]
  D -->|valid| E[Propose action]
  E --> F{Policy}
  F -->|auto| H[Write]
  F -->|needs approval| G[Person decides]
  G -->|approved or edited| H
  G -->|rejected or expired| Z[Stop]
  H --> L[Audit log]
  E --> L
  G --> L
```

## Usage example

The block below is run by a test. The model step here is the rules-based baseline, so it needs no key and no network.

```python
import tempfile
from pathlib import Path
from agentkit.approval import ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock
from agentkit.guard import clean_text, fence
from agentkit.model import BaselineClient

SCHEMA = {"type": "object", "required": ["topic"], "properties": {"topic": {"type": "string", "enum": ["billing", "other"]}}}
work = Path(tempfile.mkdtemp())
clock = FixedClock("2026-11-30")
audit = AuditLog(work / "audit.jsonl", clock)
queue = ApprovalQueue(work / "queue", audit, clock, policy={"expiry_days": 7})
client = BaselineClient({"classify": lambda p: {"topic": "billing" if "charge" in p["message"] else "other"}})

message = clean_text("Customer was charged twice <b>today</b>")
result = client.run(step="classify", system="Classify the message.", user=fence("message", message),
                    schema=SCHEMA, payload={"message": message})
assert result.ok                                   # a failed step has data=None and goes to a person
proposal = queue.propose("add_crm_note", "crm:account/A-0001", {"text": result.data["topic"]},
                         "customer message", [message], "agent", "medium")
queue.approve(proposal["id"], by="revops_lead")    # approving your own proposal is refused
done = queue.execute(proposal["id"], lambda p: {"note_id": "N-1"})
print(done["status"], verify(audit.path).reason, len(audit.entries()))
```

```text
executed ok 3
```

A longer toy agent is in [`examples/minimal_agent/`](examples/minimal_agent/). It classifies a message, proposes a note, gets approval, writes, verifies the log, runs three eval cases and checks its own manifest. Its output, from `python -m agentkit.examples.minimal_agent`:

```text
flagged for review: True
proposal P-0001: executed
audit chain: ok (3 entries)
evals: 3 of 3 passed, verdict pass
manifest: minimal-agent, risk medium
```

## What the tests prove

All data is synthetic and the company is invented. The tests show these behaviours:

- The model contract returns the same result shape from the baseline, replay and live back ends. A step that fails gives `data=None` and a reason, never a guess.
- The live client, run against a stand-in for the SDK, stops at its call cap and its output token cap. It retries once on a timeout, 429 or 5xx, stops at once on an auth error, and retries once on invalid JSON with the error appended.
- The API key never appears in a recording, a result file, an audit entry or an exception message.
- A proposal runs only if it is approved, unexpired, not already executed, and unchanged since approval. Every refused move raises an error that says why. A hand-edited file is refused.
- Editing, deleting or reordering a line of the audit log is found, and the first broken line is named.
- Each grader passes and fails the cases it should. A pass bar is declared before the run and stored with the result.
- The manifest rules hold: every write tool needs approval, a high risk agent needs approval on every write, a read-only agent has no write tool.
- The live run does nothing without `run: true` and a key, and writes no file in that case.

## How the parts work

| Part | What it does | Where |
| --- | --- | --- |
| Model contract | One `run(step, system, user, schema, ...)` call over a baseline, a replay and a live back end | `model.py` |
| Schema check | Small validator, no dependency | `schema.py` |
| Guard | Cleans, fences, flags instruction-like text, checks quotes against the source, masks contact details | `guard.py` |
| Approval queue | One file per proposal, fingerprint check, expiry, self-approval rule | `approval.py` |
| Audit log | Append-only lines, each carrying the hash of the one before | `audit.py` |
| Evals | YAML cases, seven graders, scorecard against a declared bar, side-by-side with a recorded live run | `evals.py` |
| Manifest | Loads and validates `agent.yaml` | `manifest.py` |
| Live run | Runs a build's evals once, only when asked | `live.py` |
| Clock and paths | Simulated time, repository root finder | `clock.py`, `paths.py` |

## Run it

```bash
pip install -r agentkit/requirements.txt
python -m pytest agentkit -q
python -m agentkit.examples.minimal_agent
```

A live run needs `agentkit/requirements-live.txt`, a key in the environment, and `run: true` in the build's `live/run_request.yaml`. In CI use the `agents-live-run` workflow. The model id lives in each build's `live/live_config.yaml`, never in code.

## When it stops working

| Failure | What the kit does | What a person checks first |
| --- | --- | --- |
| Call cap or token cap reached | Raises `CallCapReached`. The run ends. | The cap in the live config, and whether a loop caused it |
| Auth error | Raises `AuthStop` after one request. Never retried. | That the key secret exists and is valid |
| Timeout, 429 or 5xx twice in a row | The step returns `failure="unavailable"`. The run goes on. | The provider status, then re-run |
| Model returns invalid JSON twice | The step returns `failure="invalid_output"` with the errors | The prompt and schema, using the recording |
| Replay has no answer for a request | `ReplayError` names the step | Whether the prompt or schema changed since the recording |
| Proposal file edited after approval | `execute` refuses with a fingerprint message | Who edited the file, then propose again |
| Approval is too old | The proposal becomes `expired` | Propose again if the facts still hold |
| Audit log edited | `verify` names the first broken line. `execute` refuses to write. | The log in version control, from that line on |
| Writer fails | The proposal stays approved and the error is logged | The target system, then run `execute` again |
| Manifest invalid | `ManifestError` lists every problem | The list, in order |

## The step to cut

The instruction-phrase scan in `guard.py`. It matches 14 listed patterns and no write depends on it. A reworded instruction passes it, and a test in `test_guard.py` shows one. The approval step is what holds. The scan is kept because it costs nothing and sends odd inputs to review, but it is the least protective control here.

## Limits

- The data is synthetic, the company is invented and nothing here is a real-world result.
- The approval queue is a workflow control. Anyone who can edit the files can approve. A real system keeps approvals in the CRM or an identity-backed tool.
- The audit chain finds edits in the middle of the log. A cut tail is found only when the caller keeps the head hash elsewhere.
- Cleaning, fencing and phrase flags lower the risk of prompt injection and do not remove it.
- The live client has only been run against a stand-in, never against the real service, because no key or network was available while building it.
- Evals are only as good as their cases. A pass says the agent agrees with the cases it was given.

## Decisions a team would need to make

1. How long a proposal stays valid. The default is 7 days.
2. Which actions may be `auto`. The default is none.
3. Whether a proposer may approve their own proposal. The default is no.
4. The pass bar for each agent's evals, set before the first run.
5. The call and token budget per run for each agent.
6. Where approvals live in production: the CRM, a ticketing tool or an identity-backed service.
7. Where the audit head hash is stored so a cut tail is caught.

## What broke while building it

Filled in after the independent review.
