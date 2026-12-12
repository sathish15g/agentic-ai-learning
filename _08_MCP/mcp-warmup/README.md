# Leave MCP server

A small MCP (Model Context Protocol) server built with FastMCP, used from the terminal,
a LangChain agent, Claude Code and the Claude desktop app.

The data is hard-coded. `apply_leave` returns a confirmation sentence but **saves nothing**.

## Files

| File | What it is |
|---|---|
| `src/mcp_warmup/server.py` | The Leave server |
| `src/mcp_warmup/__init__.py` | `main()`, the entry point for `uv run mcp-warmup` |
| `server.py` | A separate, earlier warm-up server (`greet`, `add`) |
| `../leave_agent.py` | LangChain agent that uses the Leave server |

## What the server offers

| Type | Name | Returns | Who chooses to use it |
|---|---|---|---|
| Tool | `apply_leave(start, days)` | confirmation sentence | the model |
| Tool | `get_leave_policy()` | the leave policy | the model |
| Resource | `leave://policy` | the leave policy | the app or your code |
| Resource template | `leave://balance/{employee_id}` | days left (always 12) | the app or your code |
| Prompt | `draft_request(reason)` | a ready-made request to the model | the user |

The policy is both a resource and a tool: in the Claude desktop app, the model could
not fetch the resource by itself.

## Key ideas

- **Host**: the application that uses the model (Claude Code, the Claude app, `leave_agent.py`).
- **Client**: the part inside the host that speaks MCP to one server.
- **Server**: this project.
- **stdio transport**: the client starts the server as a child process and talks to it
  through standard input and output. You don't start the server yourself.
- **HTTP transport**: you start the server, and clients connect to its URL.

## Run and test

Run these from this folder.

```bash
# Start the server (it waits for a client; Ctrl+C to stop)
uv run mcp-warmup

# List tools, resources and prompts
uv run fastmcp list src/mcp_warmup/server.py --resources --prompts

# Call a tool
uv run fastmcp call src/mcp_warmup/server.py apply_leave start=2026-12-21 days=3
uv run fastmcp call src/mcp_warmup/server.py get_leave_policy

# Read a resource
uv run fastmcp call src/mcp_warmup/server.py leave://policy

# Browser tester: open the URL it prints, then click Connect
uv run fastmcp dev inspector src/mcp_warmup/server.py
```

A `VIRTUAL_ENV ... does not match` warning can be ignored.

### Raw JSON (to see the protocol)

```bash
(
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"me","version":"1"}}}'
echo '{"jsonrpc":"2.0","method":"notifications/initialized"}'
echo '{"jsonrpc":"2.0","id":2,"method":"resources/read","params":{"uri":"leave://policy"}}'
sleep 3
) | uv run mcp-warmup
```

## Using tools, resources and prompts

### From the terminal

The same `fastmcp call` command handles all three. A tool takes its name and `name=value`
arguments, a resource takes its address, and a prompt needs `--prompt`.

```bash
# tools
uv run fastmcp call src/mcp_warmup/server.py apply_leave start=2026-12-21 days=3
uv run fastmcp call src/mcp_warmup/server.py get_leave_policy

# resources
uv run fastmcp call src/mcp_warmup/server.py leave://policy
uv run fastmcp call src/mcp_warmup/server.py leave://balance/E101

# prompt
uv run fastmcp call src/mcp_warmup/server.py draft_request --prompt reason=wedding
```

### In Claude Code

| What | Type this |
|---|---|
| Read the policy | `What does @leave:leave://policy say?` |
| Read a balance | `How many days in @leave:leave://balance/E101 ?` |
| Use the prompt | `/mcp__leave__draft_request wedding` |

### In LangChain

Inside `async def main()` in `leave_agent.py`:

```python
# resource: read the data yourself
balance = await client.get_resources("leave", uris="leave://balance/E101")
print(balance[0].as_string())

# prompt: get the ready-made message, then give it to the agent
messages = await client.get_prompt("leave", "draft_request", arguments={"reason": "wedding"})
result = await agent.ainvoke({"messages": messages})
result["messages"][-1].pretty_print()
```

### Optional: a balance tool

Not in `server.py` yet. Add it above the `if __name__ == "__main__":` line if the model
should look up balances itself:

```python
@mcp.tool
def get_leave_balance(employee_id: str) -> str:
    """Get the number of leave days an employee has left."""
    return balance(employee_id)
```

```bash
uv run fastmcp call src/mcp_warmup/server.py get_leave_balance employee_id=E101
```

## Connect it to a host

### LangChain agent

Needs `GROQ_API_KEY` in the repository's `.env`. Run from the repository root:

```bash
uv run python _08_MCP/leave_agent.py
```

It uses `MultiServerMCPClient` from `langchain-mcp-adapters`:

- `get_tools()` turns MCP tools into LangChain tools.
- `get_resources()` reads the policy, which goes into the system prompt.
- MCP tools are async, so the agent is run with `ainvoke`.
- By default each call starts a new server process. To keep one running, use
  `async with client.session("leave") as session:`.

### Claude Code

```bash
claude mcp add leave -- uv run --directory "$PWD" mcp-warmup
claude mcp list
```

In a new session, `/mcp` shows the server. To remove it: `claude mcp remove leave`.

### Claude desktop app

Add this to `~/.config/Claude/claude_desktop_config.json`, using full paths
(`which uv` gives the one for `uv`):

```json
"mcpServers": {
  "leave": {
    "command": "/home/<you>/.local/bin/uv",
    "args": ["run", "--directory", "/full/path/to/_08_MCP/mcp-warmup", "mcp-warmup"]
  }
}
```

Then quit the app completely and start it again:

```bash
pkill -x claude-desktop
setsid -f claude-desktop > /dev/null 2>&1 < /dev/null
```

Check that it connected:

```bash
grep "leave" ~/.config/Claude/logs/main.log | tail
```

## Problems we hit

| Symptom | Cause and fix |
|---|---|
| `Already running asyncio in this thread` | `mcp.run()` ran on import. Keep it under `if __name__ == "__main__":`. |
| `uv run mcp-warmup` fails with `cannot import name 'main'` | `__init__.py` must define `main()`. |
| `bash: ... command not found` after pasting JSON | The JSON goes to a running server, not to the shell. |
| Desktop app doesn't know the server | It reads the config only at startup. Quit fully and reopen; closing the window is not enough. |
| Desktop app can't read the policy | The policy was only a resource. Add a tool for it. |
| `Stopped` next to `claude-desktop` | The app was paused. Run `kill %1`, then start it with `setsid -f` as above. |

## Possible next steps

- Save applications to a database or call a real HR system.
- Add a balance tool, so the model can look up an employee's remaining days.
- Try the HTTP transport: `mcp.run(transport="http", port=8000)`, with clients
  connecting to `http://127.0.0.1:8000/mcp`.
