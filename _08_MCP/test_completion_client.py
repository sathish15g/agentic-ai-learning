"""Test the leave server's completions with FastMCP's own client.

Start the HTTP server first (from _08_MCP/mcp-warmup):
    .venv/Scripts/python.exe src/mcp_warmup/server.py

Run (with the mcp-warmup venv, which has fastmcp installed):
    _08_MCP/mcp-warmup/.venv/Scripts/python.exe _08_MCP/test_completion_client.py [url]
"""

import asyncio
import sys

import mcp_types
from fastmcp import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"

PROMPT = mcp_types.PromptReference(type="ref/prompt", name="draft_request")
TEMPLATE = mcp_types.ResourceTemplateReference(type="ref/resource", uri="leave://balance/{employee_id}")


async def main() -> int:
    failed = 0

    def check(label: str, got, expected) -> None:
        nonlocal failed
        ok = got == expected
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {label} -> {got}")

    async with Client(URL) as client:
        caps = client.server_capabilities
        print(f"connected to {URL}")
        print(f"completions announced: {caps.completions is not None if caps else None}")

        for label, ref, arg, value, expected in [
            ("prefix 'w'", PROMPT, "reason", "w", ["wedding"]),
            ("prefix 'm'", PROMPT, "reason", "m", ["medical"]),
            ("empty prefix", PROMPT, "reason", "", ["wedding", "medical", "vacation", "family emergency"]),
            ("no match 'x'", PROMPT, "reason", "x", []),
            ("resource template", TEMPLATE, "employee_id", "E", []),
        ]:
            completion = await client.complete(ref=ref, argument={"name": arg, "value": value})
            check(label, completion.values, expected)

    print(f"\n{'ALL PASSED' if not failed else f'{failed} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
