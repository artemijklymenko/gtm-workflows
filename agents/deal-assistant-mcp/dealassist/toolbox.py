"""A small client wrapper: call a tool on the MCP server through the protocol and get (ok, result or error) back.

The assistant, the demo and the evals all go through this, so they exercise the real protocol (list, call, error flag)
and not a shortcut into the service.
"""
import json
import re

import anyio

from mcp import Client

REFUSED_RE = re.compile(r"REFUSED \[(\w+)\] (.*)", re.S)


def parse_tool_result(result):
    """(ok, payload). On success the payload is the decoded JSON. On failure it is {'code', 'message'}."""
    text = "".join(getattr(c, "text", "") for c in result.content)
    if result.is_error:
        m = REFUSED_RE.search(text)
        if m:
            return False, {"code": m.group(1), "message": m.group(2).strip()}
        first = text.strip().splitlines()[1].strip() if "validation error" in text and len(text.strip().splitlines()) > 1 else text[:200]
        return False, {"code": "invalid_argument", "message": f"the tool rejected the arguments: {first}"[:300]}
    try:
        return True, json.loads(text)
    except ValueError:
        return False, {"code": "bad_result", "message": "the tool returned text that is not JSON"}


class ProtocolToolbox:
    """Calls tools over an open MCP client. Use as `async with ProtocolToolbox(server) as tb`."""

    def __init__(self, server):
        self._client = Client(server)
        self.tools = []
        self.calls = []

    async def __aenter__(self):
        await self._client.__aenter__()
        self.tools = (await self._client.list_tools()).tools
        return self

    async def __aexit__(self, *exc):
        return await self._client.__aexit__(*exc)

    async def call(self, tool, args):
        res = await self._client.call_tool(tool, args)
        ok, payload = parse_tool_result(res)
        self.calls.append({"tool": tool, "args": args, "ok": ok, "code": None if ok else payload["code"]})
        return ok, payload


def run_sync(coro_fn, *args):
    """Run an async function from sync code. Each call gets its own event loop."""
    return anyio.run(coro_fn, *args)
