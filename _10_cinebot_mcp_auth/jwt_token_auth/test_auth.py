"""
AUTH CHECKS -- no LLM, just MCPAdapter + tokens against the running server
==========================================================================
    terminal 1:  uv run python cinebot_server.py
    terminal 2:  uv run python test_auth.py
"""
import asyncio
import os
import warnings

from dotenv import load_dotenv
from fastmcp import Client
from langchain.mcp import MCPAdapter

warnings.filterwarnings("ignore", message=".*langchain.mcp.*beta.*")
load_dotenv("tokens.env")

URL = "http://127.0.0.1:8003/mcp"


async def tools_as(token: str | None) -> dict:
    """List the tools visible to this token (None = no Authorization header)."""
    async with MCPAdapter(Client(URL, auth=token)) as adapter:
        return {t.name: t for t in await adapter.list_tools()}


async def call(token: str, tool: str, args: dict):
    async with MCPAdapter(Client(URL, auth=token)) as adapter:
        tools = {t.name: t for t in await adapter.list_tools()}
        if tool not in tools:
            return f"(tool '{tool}' not visible to this token)"
        out = await tools[tool].ainvoke(args)
        return out[0]["text"] if isinstance(out, list) else out


async def expect_rejected(label: str, token: str | None):
    try:
        await tools_as(token)
        print(f"FAIL  {label}: was accepted")
    except Exception as e:
        print(f"ok    {label}: rejected ({type(e).__name__}: {str(e)[:70]})")


async def main():
    T = {k: os.environ[k] for k in ["SATHISH_TOKEN", "PRIYA_TOKEN", "ADMIN_TOKEN", "EXPIRED_TOKEN", "FORGED_TOKEN"]}

    print("--- 1. Bad or missing tokens never reach a tool")
    await expect_rejected("no token", None)
    await expect_rejected("garbage token", "not-a-jwt")
    await expect_rejected("expired token", T["EXPIRED_TOKEN"])
    await expect_rejected("forged token (other key)", T["FORGED_TOKEN"])

    print("\n--- 2. Scopes decide which tools a token sees")
    print("user  sees:", sorted(await tools_as(T["SATHISH_TOKEN"])))
    print("admin sees:", sorted(await tools_as(T["ADMIN_TOKEN"])))

    print("\n--- 3. Identity comes from the token, not from the model")
    print(await call(T["SATHISH_TOKEN"], "book_seats", {"movie_title": "jailer2", "number_of_seat": 3}))
    print(await call(T["PRIYA_TOKEN"], "book_seats", {"movie_title": "leo", "number_of_seat": 2}))
    print("sathish:", await call(T["SATHISH_TOKEN"], "my_bookings", {}))
    print("priya:  ", await call(T["PRIYA_TOKEN"], "my_bookings", {}))
    print("priya cancels sathish's #101:", await call(T["PRIYA_TOKEN"], "cancel_booking", {"booking_id": 101}))

    print("\n--- 4. Admin-only tool")
    print("sathish:", await call(T["SATHISH_TOKEN"], "upgrade_to_vip", {"user_id": "sathish"}))
    print("admin:  ", await call(T["ADMIN_TOKEN"], "upgrade_to_vip", {"user_id": "sathish"}))
    print(await call(T["SATHISH_TOKEN"], "book_seats", {"movie_title": "pushpa 3", "number_of_seat": 1}))


if __name__ == "__main__":
    asyncio.run(main())
