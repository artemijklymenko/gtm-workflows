# Connecting a client

The server speaks the Model Context Protocol over stdio. Any client that can start a local process can use it.

## Client configuration

A generic entry for a client that reads a list of servers. Names differ between clients, the three parts do not.

```json
{
  "servers": {
    "deal-assistant": {
      "command": "python",
      "args": ["agents/deal-assistant-mcp/serve.py"],
      "env": {
        "DEALASSIST_CALLER": "R04",
        "DEALASSIST_STATE_DIR": "agents/deal-assistant-mcp/out/runtime"
      }
    }
  }
}
```

Run the client from the repository root so the relative paths resolve.

| Variable | Meaning | Default |
| --- | --- | --- |
| `DEALASSIST_CALLER` | The rep id the session acts as. | none, the server refuses to start without it |
| `DEALASSIST_STATE_DIR` | Where proposals, the overlay file and the audit log are kept. | `out/runtime` |
| `DEALASSIST_CONFIG` | A different `config.yaml`. | the one in the build folder |

An unknown rep id starts a session that is refused for every tool.

## Try it without a client

```text
DEALASSIST_CALLER=R04 python agents/deal-assistant-mcp/serve.py
```

The process waits for protocol messages on standard input. The tests in `tests/test_server.py` show the calls a client makes: list the tools, then call one.

## What the caller id is

The caller id in the environment is a stand-in for a sign-in. The model cannot change it, and no tool takes a caller argument. One server process serves one person. In a real deployment the chat tool passes the identity of the signed-in user, and the server must never accept an identity that the model supplied.

## What a production deployment adds

- Single sign-on. The identity comes from the identity provider and is mapped to a CRM user, not read from an environment variable.
- The CRM's own API behind the same tool contracts. The tool names, arguments and result shapes stay as they are. The data layer in `dealassist/data.py` is the part that is replaced, and `dealassist/permissions.py` stays the one place where scope is decided.
- Rate limits per user and per tool, and a cap on rows per call that the CRM can enforce too.
- Approval decisions in the team's own tool, so an approver sees the proposal where they already work.
- The audit log in storage that the server process cannot rewrite, with its head hash kept elsewhere.
- Field-level rules from the CRM, for example fields that finance may not see.
- A review of what record text can reach the model. Cleaning and fencing reduce the risk of injected text. They do not remove it.
