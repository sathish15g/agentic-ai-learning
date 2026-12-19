"""
CINEBOT CLIENT -- OAuth 2.1 login through Keycloak, then a LangChain agent
=========================================================================
First run:
  * fastmcp's OAuth helper follows the discovery chain (401 -> metadata -> /register),
    starts a small local callback server and OPENS YOUR BROWSER at the Keycloak login page.
  * You log in (e.g. as sathish). Keycloak -> CineBot server -> back to this script.
  * The tokens are saved ENCRYPTED on disk (oauth2/.client_tokens/).
Later runs reuse the saved token, or refresh it silently, so no browser.

    terminal 1:  uv run python cinebot_server.py
    terminal 2:  uv run python cinebot_client.py            # login + whoami + agent
                 uv run python cinebot_client.py --logout   # forget saved tokens (log in as someone else)

Needs GROQ_API_KEY (repo root .env) and CLIENT_TOKEN_KEY (oauth2/.env).
"""
import asyncio
import os
import shutil
import sys
import warnings
from pathlib import Path

from dotenv import load_dotenv
from fastmcp import Client
from fastmcp.client.auth import OAuth
from key_value.aio.stores.filetree import (
    FileTreeStore,
    FileTreeV1CollectionSanitizationStrategy,
    FileTreeV1KeySanitizationStrategy,
)
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.mcp import MCPAdapter

warnings.filterwarnings("ignore", message=".*langchain.mcp.*beta.*")
HERE = Path(__file__).parent
load_dotenv(HERE / ".env")
load_dotenv(HERE.parent.parent / ".env")          # repo root: GROQ_API_KEY

MCP_URL = os.getenv("MCP_BASE_URL", "http://localhost:8004") + "/mcp"
TOKEN_DIR = HERE / ".client_tokens"


def token_store():
    """Tokens on disk, encrypted with CLIENT_TOKEN_KEY (Fernet). Never stored in plain text."""
    key = os.getenv("CLIENT_TOKEN_KEY")
    if not key:
        raise SystemExit("Missing CLIENT_TOKEN_KEY in oauth2/.env")
    TOKEN_DIR.mkdir(exist_ok=True)
    files = FileTreeStore(
        data_directory=TOKEN_DIR,
        key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(TOKEN_DIR),
        collection_sanitization_strategy=FileTreeV1CollectionSanitizationStrategy(TOKEN_DIR),
    )
    return FernetEncryptionWrapper(key_value=files, source_material=key, salt="cinebot-client-tokens",
                                   raise_on_decryption_error=False)


def mcp_client() -> Client:
    oauth = OAuth(
        scopes=["openid", "profile", "email"],
        client_name="CineBot LangChain agent",
        token_storage=token_store(),
    )
    return Client(MCP_URL, auth=oauth)


async def main():
    if "--logout" in sys.argv:
        shutil.rmtree(TOKEN_DIR, ignore_errors=True)
        print("Saved tokens removed. The next run will open the Keycloak login again.")
        return

    print(f"Connecting to {MCP_URL} (a browser opens if you are not logged in yet) ...")
    async with MCPAdapter(mcp_client()) as adapter:
        tools = {t.name: t for t in await adapter.list_tools()}
        print("\ntools for this user:", sorted(tools))

        me = await tools["whoami"].ainvoke({})
        print("\nwhoami (from the Keycloak token):", me[0]["text"] if isinstance(me, list) else me)

        model = init_chat_model("openai/gpt-oss-120b", model_provider="groq",
                                api_key=os.getenv("GROQ_API_KEY"), temperature=0, max_retries=2)
        agent = create_agent(
            model=model,
            tools=list(tools.values()),
            system_prompt=("You are CineBot, a movie ticket assistant. The user is signed in through Keycloak; "
                           "the tools already know who they are. Only CineBot admins can upgrade users to VIP. "
                           "Use the tools for movies, bookings and perks."),
        )
        for question in ["What movies are showing?",
                         "Book 2 seats for Leo in the back row, then show my bookings."]:
            print(f"\n>>> {question}")
            result = await agent.ainvoke({"messages": [{"role": "user", "content": question}]})
            print(result["messages"][-1].text)


if __name__ == "__main__":
    asyncio.run(main())
