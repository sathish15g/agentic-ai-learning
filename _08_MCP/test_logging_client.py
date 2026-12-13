"""Test the leave server's `logging` capability with FastMCP's client.

The server's apply_leave tool sends log messages (ctx.info / ctx.warning) to the
client while it runs. This client collects them with a log_handler.

Start the HTTP server first (from _08_MCP/mcp-warmup):
    .venv/Scripts/python.exe src/mcp_warmup/server.py

Run from the repo root:
    uv run --project _08_MCP/mcp-warmup python _08_MCP/test_logging_client.py [url]
"""

import asyncio
import sys

from fastmcp import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"


async def main() -> int:
    failed = 0

    def check(label: str, ok: bool, detail: str = "") -> None:
        nonlocal failed
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' -> ' + detail) if detail else ''}")

    received: list[tuple[str, str]] = []

    async def on_log(message) -> None:
        received.append((str(message.level), str(message.data)))

    async with Client(URL, log_handler=on_log) as client:
        caps = client.server_capabilities
        print(f"connected to {URL}")
        check("announces 'logging'", bool(caps and caps.logging is not None))

        result = await client.call_tool("apply_leave", {"start": "2026-12-15", "days": 2})
        await asyncio.sleep(0.3)  # let log notifications arrive
        print(f"  tool result: {result.data!r}")
        print(f"  logs: {received}")
        check("tool still returns its result", result.data == "Applied for 2 days from 2026-12-15")
        check("info log received", any(lvl == "info" and "Applying 2 days" in d for lvl, d in received))
        check("no warning for 2 days", not any(lvl == "warning" for lvl, _ in received))

        received.clear()
        await client.call_tool("apply_leave", {"start": "2026-12-15", "days": 25})
        await asyncio.sleep(0.3)
        print(f"  logs: {received}")
        check("warning log received for 25 days", any(lvl == "warning" and "20-day" in d for lvl, d in received))

    print(f"\n{'ALL PASSED' if not failed else f'{failed} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
