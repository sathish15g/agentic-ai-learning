"""
LangChain MCPAdapter client for CineBot  (langchain.mcp, langchain >= 1.4, beta)
================================================================================
MCPAdapter is the newer, built-in replacement for MultiServerMCPClient.
It is built on fastmcp, so it lives in the SAME world as the fastmcp server
(mcp 2.x) -- unlike langchain-mcp-adapters, which needs mcp < 2.

Compared with MultiServerMCPClient:
  * `async with MCPAdapter(target) as adapter:`   (context manager)
  * `await adapter.list_tools()`                  (not get_tools)
  * transport is inferred from the target: URL -> HTTP, server object -> in-memory,
    {"mcpServers": {...}} -> several servers (tool names get prefixed: cinebot_book_seats)
  * tools only (no prompts / resources)

The project venv has langchain 1.3.x, so add the new version just for this run:
    terminal 1:  uv run --with fastmcp python cinebot_server_fastmcp.py
    terminal 2:  uv run --with "langchain[mcp]>=1.4.0" python cinebot_mcpadapter_client.py
"""
import asyncio

from langchain.mcp import MCPAdapter

import cinebot_server_fastmcp  # only for part 2 (in-memory)

URL = "http://127.0.0.1:8002/mcp"


async def part1_http():
    print("\n=== 1. MCPAdapter -> fastmcp server over HTTP ===")
    async with MCPAdapter(URL) as adapter:
        tools = {t.name: t for t in await adapter.list_tools()}
        print("tools:", list(tools))
        print(await tools["book_seats"].ainvoke(
            {"user_name": "Sathish", "movie_title": "kantara 2", "number_of_seat": 4}))
        print(await tools["my_bookings"].ainvoke({"user_name": "Sathish"}))


async def part2_in_memory():
    print("\n=== 2. MCPAdapter in-memory (pass the server object) ===")
    async with MCPAdapter(cinebot_server_fastmcp.mcp) as adapter:
        tools = {t.name: t for t in await adapter.list_tools()}
        print(await tools["list_movies"].ainvoke({}))


async def part3_config():
    print("\n=== 3. MCPAdapter with an MCPConfig dict (multi-server shape) ===")
    config = {"among ": {"cinebot": {"url": URL}}}   # no "transport" key: inferred from url
    async with MCPAdapter(config) as adapter:
        print("tools:", [t.name for t in await adapter.list_tools()])


async def main():
    await part1_http()
    await part2_in_memory()
    await part3_config()


if __name__ == "__main__":
    asyncio.run(main())
