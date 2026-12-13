"""Test the leave server's elicitation (the server asks the client a question).

Elicitation is a CLIENT capability: the client announces it in `initialize` only if
it has an elicitation handler. This script connects four times to show the difference.

Start the HTTP server first (from _08_MCP/mcp-warmup):
    .venv/Scripts/python.exe src/mcp_warmup/server.py

Run from the repo root:
    uv run --project _08_MCP/mcp-warmup python _08_MCP/test_elicitation_client.py [url]
"""

import asyncio
import sys

from fastmcp import Client
from fastmcp.client.elicitation import ElicitResult

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"
ARGS = {"start": "2026-12-15", "days": 2}
asked: list[str] = []


def handler(action: str, value: bool = True):
    async def on_elicit(message, response_type, params, context):
        asked.append(message)
        if action == "accept":
            return ElicitResult(action="accept", content={"value": value})
        return ElicitResult(action=action)

    return on_elicit


async def run(label: str, mode: str = "legacy", **client_kwargs) -> str:
    # Elicitation needs the stateful handshake; "legacy" forces it (default "auto" picks 2026-07-28).
    asked.clear()
    async with Client(URL, mode=mode, **client_kwargs) as client:
        result = await client.call_tool("apply_leave_confirmed", ARGS)
    print(f"  [{label}] asked={asked} -> {result.data!r}")
    return result.data


async def main() -> int:
    failed = 0

    def check(label: str, ok: bool) -> None:
        nonlocal failed
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {label}\n")

    out = await run("no handler (elicitation NOT announced)")
    check("without a handler the tool falls back and nothing is applied",
          out.startswith("Not applied: this client can't ask") and not asked)

    out = await run("handler, but mode=auto -> 2026-07-28", mode="auto", elicitation_handler=handler("accept", True))
    check("even with a handler, the stateless 2026-07-28 protocol can't elicit",
          out.startswith("Not applied: this client can't ask") and not asked)

    out = await run("handler accepts, answers yes", elicitation_handler=handler("accept", True))
    check("accept + yes -> applied",
          out == "Applied for 2 days from 2026-12-15" and asked == ["Apply 2 days of leave from 2026-12-15?"])

    out = await run("handler accepts, answers no", elicitation_handler=handler("accept", False))
    check("accept + no -> not applied", out == "Not applied: you answered no" and len(asked) == 1)

    out = await run("handler declines", elicitation_handler=handler("decline"))
    check("decline -> not applied", out == "Not applied: you declined" and len(asked) == 1)

    print("ALL PASSED" if not failed else f"{failed} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
