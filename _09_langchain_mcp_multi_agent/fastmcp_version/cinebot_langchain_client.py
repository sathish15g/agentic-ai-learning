"""
LangChain client for the FastMCP CineBot server
===============================================
Runs in the normal project venv (langchain-mcp-adapters, mcp 1.x).
The server runs in its own environment with fastmcp 4 (mcp 2.x).
They can't share an environment, but MCP is a protocol: over HTTP they talk fine.

RUN:
    terminal 1:  uv run --with fastmcp python cinebot_server_fastmcp.py
    terminal 2:  uv run python cinebot_langchain_client.py
"""
import asyncio

from langchain_mcp_adapters.client import MultiServerMCPClient

URL = "http://127.0.0.1:8002/mcp"


async def main():
    client = MultiServerMCPClient({"cinebot": {"transport": "streamable_http", "url": URL}})
    tools = {t.name: t for t in await client.get_tools()}
    print("tools:", list(tools))

    print(await tools["list_movies"].ainvoke({}))
    print(await tools["book_seats"].ainvoke(
        {"user_name": "Sathish", "movie_title": "leo", "number_of_seat": 2, "preferred_row": "back"}))
    print(await tools["my_bookings"].ainvoke({"user_name": "Sathish"}))


if __name__ == "__main__":
    asyncio.run(main())
