The full write-up behind the build's page: method, worked examples and every result.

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

A longer toy agent is in [`examples/minimal_agent/`](../examples/minimal_agent/). It classifies a message, proposes a note, gets approval, writes, verifies the log, runs three eval cases and checks its own manifest. Its output, from `python -m agentkit.examples.minimal_agent`:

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
- The API key never appears in a recording, a result file or an exception message, and key-shaped text is scrubbed from audit entries.
- A proposal runs only if it is approved, unexpired, not already executed, and unchanged since approval. Every refused move raises an error that says why. A hand-edited file is refused.
- Editing, deleting or reordering a line of the audit log is found, and the first broken line is named.
- Each grader passes and fails the cases it should. A pass bar is declared before the run and stored with the result.
- The manifest rules hold: every write tool needs approval, a high risk agent needs approval on every write, a read-only agent has no write tool.
- The live run does nothing without `run: true` and a key, and writes no file in that case.

## How the parts work

| Part | What it does | Does not protect against | Where |
| --- | --- | --- | --- |
| Model contract | One `run(step, system, user, schema, ...)` call over a baseline, a replay and a live back end | A wrong answer that is valid, or one that obeyed hostile text | `model.py` |
| Schema check | Small validator, no dependency | A well-formed answer that is wrong | `schema.py` |
| Guard | Cleans, fences, flags instruction-like text, checks quotes against the source, masks contact details | A reworded injection. A quote that is in the source but does not support the claim | `guard.py` |
| Approval queue | One file per proposal, fingerprint check, expiry, self-approval rule | Anyone who can edit the files and the log. Two people acting on one proposal at the same moment | `approval.py` |
| Audit log | Append-only lines, each carrying the hash of the one before | A cut or extended tail, or a rewrite with recomputed hashes, unless the head hash is kept elsewhere | `audit.py` |
| Evals | YAML cases, seven graders, scorecard against a declared bar, side-by-side with a recorded live run | Cases that are too easy | `evals.py` |
| Manifest | Loads and validates `agent.yaml` | An agent that does more than it declares | `manifest.py` |
| Live run | Runs a build's evals once, only when asked | An entry module that sends real data | `live.py` |
| Clock and paths | Simulated time, repository root finder | A caller that reads the real clock | `clock.py`, `paths.py` |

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

The instruction-phrase scan in `guard.py`. It is a tripwire, not the protection. It matches 14 listed patterns and no write depends on it. A reworded instruction passes it, and a test in `test_guard.py` shows one. Ordinary business text can trip it too ("act as a liaison"). The approval step is what holds. The scan is kept because it costs nothing and sends odd inputs to review, but it is the least protective control here.

## Limits

- The data is synthetic, the company is invented and nothing here is a real-world result.
- The approval queue is a workflow control. Anyone who can edit the files and the log can approve. The fingerprint covers action, target and payload only. The proposer and the proposal time are checked against the audit log, not the fingerprint. `propose` is safe for several processes on a POSIX system. `approve`, `reject` and `execute` are not guarded against two callers on one proposal at the same moment, so a writer must be safe to run twice.
- The audit chain finds an edited, deleted, reordered or hand-added line. `verify(path)` alone does not find a cut tail, a line appended with a correct hash (the hash needs no key) or a full rewrite. Finding those needs `verify(path, expected_head=...)` with the head hash stored where the editor cannot reach. `execute` checks the chain without a head, so an editor who also cuts the tail could remove the record of an execution.
- Cleaning, fencing and phrase flags lower the risk of prompt injection and do not remove it. A grounded quote proves the words are in the source, not that they support the claim.
- The live client has only been run against a stand-in, never against the real service, because no key or network was available while building it. A request that failed twice with a transient error is not written to the recording.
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

A separate review attacked each control by removing it and checking that a test failed.

- The audit log accepted a line with an extra field, because only the named fields are hashed. `verify` now refuses it. A cut tail, a line appended with a correct hash and a rebuilt chain are now each pinned by a test, and the README says what a cut tail needs.
- The approval queue trusted `proposed_by` and `expires_at` from the file, and neither is in the fingerprint. A hand edit could allow self approval or extend an expired approval. Both are now checked against the audit log. Two processes proposing at once crashed or reused an id. The queue folder and the log are now locked for the write.
- Eval graders passed when the expectation asked for nothing (a missing `value`, an empty `values`), accepted `True` as `1`, crashed on a list-valued answer that held objects and never looked inside list items that were objects. Such expectations are now refused before any step runs.
- The side-by-side scorecard dropped the heading of the live block, and a pass bar that was not a number crashed with a type error. Both are fixed.
- Guard and schema: look-alike angle brackets survived cleaning, a negative length cap cut one character, and an enum let `False` match `0`. Gaps in the tests for the build path check, key scrubbing in result files and two manifest rules were closed.
