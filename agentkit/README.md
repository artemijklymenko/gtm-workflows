# Agent controls kit

*One set of controls so an AI agent never writes to the CRM unchecked*

**From my work.** I introduced a governed operating model for AI and automation across finance, marketing, operations and analytics, with a person approving sensitive actions in the CRM and in BI tools. This kit is those controls as shared code.

## What this does for a revenue team

Seven agent builds in this repository each ask a language model to make a judgement. A revenue operations lead needs the same answers about every one of them. What may it read and write? Who approved the write? How often is it right? This library answers those questions in code, with the same model contract, text cleaning, approval queue, tamper-evident log and test harness for every agent.

## The controls on one page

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

| Control | What it does | Does not protect against |
| --- | --- | --- |
| Model contract | One call over a baseline, a replay and a live back end | A wrong answer that is valid, or one that obeyed hostile text |
| Guard | Cleans, fences and flags instruction-like text, and checks quotes against the source | A reworded injection |
| Approval queue | One file per proposal, fingerprint check, expiry, self-approval rule | Anyone who can edit the files and the log |
| Audit log | Append-only lines, each carrying the hash of the one before | A cut tail or a full rewrite, unless the head hash is kept elsewhere |
| Evals | YAML cases, seven graders, a pass bar declared before the run | Cases that are too easy |
| Manifest | Loads and validates `agent.yaml` | An agent that does more than it declares |

## What the tests show

All data is synthetic and the company is invented.

- A step that fails gives `data=None` and a reason, never a guess.
- A proposal runs only if it is approved, unexpired, not already executed and unchanged since approval. A hand-edited file is refused.
- Editing, deleting or reordering a line of the audit log is found, and the first broken line is named.
- The API key never appears in a recording, a result file or an exception message.
- The live run does nothing without `run: true` and a key.
- The instruction-phrase scan matches 14 listed patterns and a reworded instruction passes it. It is the least protective control here.

## Limits

- The data is synthetic, the company is invented and nothing here is a real-world result.
- The approval queue is a workflow control. Anyone who can edit the files and the log can approve.
- The audit chain finds an edited, deleted, reordered or hand-added line. A cut tail or a full rewrite needs the head hash stored where the editor cannot reach.
- Cleaning, fencing and phrase flags lower the risk of prompt injection and do not remove it.
- The live client has only been run against a stand-in, never against the real service.
- Evals are only as good as their cases. A pass says the agent agrees with the cases it was given.

## How an agent uses it

The block below is run by a test. The model step is the rules-based baseline, so it needs no key and no network.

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

A longer toy agent is in [examples/minimal_agent/](examples/minimal_agent/).

## Run and test

```bash
python -m agentkit.examples.minimal_agent
python -m pytest agentkit -q
```

A live run needs a key in the environment, and the model id lives in each build's live config, never in code.

## More

- [DESIGN.md](DESIGN.md): the thinking before the code
- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result
- [notes/CHANGELOG.md](notes/CHANGELOG.md)
