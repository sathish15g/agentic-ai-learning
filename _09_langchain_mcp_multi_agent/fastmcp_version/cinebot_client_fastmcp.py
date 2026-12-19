"""
CINEBOT CLIENT -- standalone FastMCP version
============================================
Two ways to talk to the FastMCP CineBot server with fastmcp.Client:

  1. over HTTP   -> server must be running on port 8002
  2. in-memory   -> pass the server OBJECT, no port, no process

The LangChain client is in cinebot_langchain_client.py, run from the normal
project venv: fastmcp 4 needs mcp>=2, langchain-mcp-adapters needs mcp<2,
so they cannot share one environment (they still talk fine over HTTP).

RUN (fastmcp is not in the project venv, so add it just for these runs):
    terminal 1:  uv run --with fastmcp python cinebot_server_fastmcp.py
    terminal 2:  uv run --with fastmcp python cinebot_client_fastmcp.py
"""
import asyncio

from fastmcp import Client

import cinebot_server_fastmcp  # only needed for part 2 (in-memory)

URL = "http://127.0.0.1:8002/mcp"


async def part1_fastmcp_over_http():
    print("\n=== 1. fastmcp.Client over HTTP ===")
    # The transport is inferred from the target: a URL means HTTP.
    async with Client(URL) as client:               # connect (+ handshake) ... disconnect
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools])

        result = await client.call_tool(
            "book_seats",
            {"user_name": "Sathish", "movie_title": "jailer2", "number_of_seat": 3, "preferred_row": "front"},
        )
        print("book_seats ->", result.data)           # .data = the tool's return value

        # Validation error from the server (number_of_seat > 10).
        # call_tool raises by default; raise_on_error=False returns it instead.
        bad = await client.call_tool(
            "book_seats",
            {"user_name": "Sathish", "movie_title": "leo", "number_of_seat": 15},
            raise_on_error=False,
        )
        print("15 seats   -> is_error =", bad.is_error, "|", bad.content[0].text[:90])


async def part2_fastmcp_in_memory():
    print("\n=== 2. fastmcp.Client in-memory (no server process needed) ===")
    # Pass the FastMCP object instead of a URL: client and server share this process.
    async with Client(cinebot_server_fastmcp.mcp) as client:
        print((await client.call_tool("upgrade_to_vip", {"user_name": "Priya"})).data)
        r = await client.call_tool("book_seats", {"user_name": "Priya", "movie_title": "leo", "number_of_seat": 2})
        print(r.data)
    # NOTE: these bookings live in THIS script's copy of the server, not in the
    # HTTP server on port 8002. Two processes = two separate BOOKINGS dicts.


async def main():
    await part1_fastmcp_over_http()
    await part2_fastmcp_in_memory()


if __name__ == "__main__":
    asyncio.run(main())
