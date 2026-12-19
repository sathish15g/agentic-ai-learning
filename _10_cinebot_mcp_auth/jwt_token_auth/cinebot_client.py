"""
CINEBOT AGENT -- LangChain create_agent + MCPAdapter + bearer token
===================================================================
The token decides who the agent acts for. Change USER_TOKEN to PRIYA_TOKEN
and the same questions act on Priya's bookings instead.

    terminal 1:  uv run python cinebot_server.py
    terminal 2:  uv run python cinebot_client.py
Needs GROQ_API_KEY (read from this folder's .env or the repo root's .env).
"""
import asyncio
import os
import warnings
from pathlib import Path

from dotenv import load_dotenv
from fastmcp import Client
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.mcp import MCPAdapter

warnings.filterwarnings("ignore", message=".*langchain.mcp.*beta.*")
HERE = Path(__file__).parent
load_dotenv(HERE / "tokens.env")
load_dotenv(HERE.parent / ".env")          # _10_cinebot_mcp_auth/.env (optional)
load_dotenv(HERE.parent.parent / ".env")   # repo root .env (GROQ_API_KEY)

URL = "http://127.0.0.1:8003/mcp"
USER_TOKEN = os.environ["SATHISH_TOKEN"]


async def main():
    model = init_chat_model("openai/gpt-oss-120b", model_provider="groq",
                            api_key=os.getenv("GROQ_API_KEY"), temperature=0, max_retries=2)

    # The bearer token goes on the fastmcp Client; MCPAdapter turns its tools into LangChain tools.
    async with MCPAdapter(Client(URL, auth=USER_TOKEN)) as adapter:
        tools = await adapter.list_tools()
        print("tools for this token:", [t.name for t in tools])

        agent = create_agent(
            model=model,
            tools=tools,
            system_prompt=("You are CineBot, a movie ticket assistant. The user is already signed in; "
                           "the tools know who they are. Use the tools for movies, bookings and perks."),
        )

        for question in [
            "What movies are showing?",
            "Book 2 seats for Leo in the back row, then show my bookings.",
            "Upgrade me to VIP.",
        ]:
            print(f"\n>>> {question}")
            result = await agent.ainvoke({"messages": [{"role": "user", "content": question}]})
            print(result["messages"][-1].text)


if __name__ == "__main__":
    asyncio.run(main())
