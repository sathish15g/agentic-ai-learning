"""A LangChain agent that uses the tools of the Leave MCP server."""

import asyncio
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient

load_dotenv()

SERVER_DIR = Path(__file__).parent / "mcp-warmup"
print(SERVER_DIR)


async def main() -> None:
    # The client starts the server itself, so you don't need to run it first.
    client = MultiServerMCPClient(
        {
            "leave": {
                "transport": "stdio",
                "command": "uv",
                "args": ["run", "--directory", str(SERVER_DIR), "mcp-warmup"],
            }
        }
    )

    tools = await client.get_tools()  # apply_leave
    policy = (await client.get_resources("leave", uris="leave://policy"))[0]

    agent = create_agent(
        "groq:openai/gpt-oss-120b",
        tools=tools,
        system_prompt=f"You are a leave assistant. Company policy: {policy.as_string()}",
    )

    question = input("You: ")
    # MCP tools are async, so use ainvoke, not invoke.
    result = await agent.ainvoke({"messages": [{"role": "user", "content": question}]})

    for message in result["messages"]:
        message.pretty_print()

        # resource: read the data yourself
    balance = await client.get_resources("leave", uris="leave://balance/E101")
    print(balance[0].as_string())          # E101 has 12 days left

    # prompt: get the ready-made message, then give it to the agent
    messages = await client.get_prompt("leave", "draft_request", arguments={"reason": "wedding"})
    result = await agent.ainvoke({"messages": messages})
    result["messages"][-1].pretty_print()

if __name__ == "__main__":
    asyncio.run(main())
