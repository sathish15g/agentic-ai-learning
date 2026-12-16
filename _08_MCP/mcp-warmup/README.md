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
| `agents/leave_agent.py` | LangChain agent that uses the Leave server |
| `tests/test_completion.py` | Raw-HTTP test of the `completions` capability |
| `tests/test_completion_client.py` | Same test, through FastMCP's `Client` |
| `tests/test_logging_client.py` | Tests server log messages reaching the client |
| `tests/test_elicitation_client.py` | Tests the server asking the client a question |

## What the server offers

| Type | Name | Returns | Who chooses to use it |
|---|---|---|---|
| Tool | `apply_leave(start, days)` | confirmation sentence | the model |
| Tool | `apply_leave_confirmed(start, days)` | asks the user to confirm first (elicitation), then applies | the model |
| Tool | `get_leave_policy()` | the leave policy | the model |
| Resource | `leave://policy` | the leave policy | the app or your code |
| Resource template | `leave://balance/{employee_id}` | days left (always 12) | the app or your code |
| Prompt | `draft_request(reason)` | a ready-made request to the model | the user |

The policy is both a resource and a tool: in the Claude desktop app, the model could
not fetch the resource by itself.

It also announces these capabilities in `initialize`: `tools`, `resources`, `prompts`,
`logging` and `completions` (see "Capabilities" below).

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

uv run python leave_agent.py 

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
# needs langchain + langchain-mcp-adapters, which conflict with fastmcp 4 (mcp 2.x),
# so run it from an env that has them (e.g. the repo root .venv), not this project's venv:
<repo>/.venv/Scripts/python.exe agents/leave_agent.py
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

## Test protocol version negotiation (HTTP)

Over stdio there is no URL to poke at, so serve the same server over Streamable
HTTP and send raw `initialize` requests with `curl`. Change only the run line at
the bottom of `src/mcp_warmup/server.py`:

```python
if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8000)
```

`mcp-warmup.exe` (and `uv run mcp-warmup`) call `mcp.run()` from `__init__.py`,
so the stdio setups for MCPJam, VS Code and LangChain keep working.

Start it and check that `/mcp` answers:

```bash
.venv/Scripts/python.exe src/mcp_warmup/server.py
curl -i http://127.0.0.1:8000/mcp
# 400 "Missing session ID" is correct: the endpoint is up and wants an MCP request.
```

### Ask for the legacy version (2025-06-18)

The `Accept` header must list both `application/json` and `text/event-stream`.

```bash
curl -i -X POST http://127.0.0.1:8000/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl-test","version":"0.1"}}}'
```

Response (shortened):

```
HTTP/1.1 200 OK
content-type: text/event-stream
mcp-session-id: 991e149e02fd4b8e9d72fc48e8881486

event: message
data: {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18","capabilities":{...},"serverInfo":{"name":"Leave","version":"4.0.9"}}}
```

- The server accepted the version and echoed `2025-06-18`.
- `mcp-session-id` is the stateful part of the older protocol. Send it on every later request.
- The reply is an SSE stream: the JSON-RPC message is in the `data:` line.

### Ask for a version the server doesn't know (2024-01-01)

Same request with `"protocolVersion":"2024-01-01"`. The reply is still `200 OK`, but:

```
data: {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-11-25", ...}}
```

The server doesn't fail. It counter-offers its newest stateful version
(`2025-11-25`). The client then decides whether it can speak that version or
should disconnect. That is the whole negotiation: the client proposes, the
server accepts or counter-offers. The server also accepted `2025-03-26`,
`2025-06-18` and `2025-11-25` when we tried them.

### MCPJam Inspector

Add an **HTTP** server with the URL:

```
http://127.0.0.1:8000/mcp
```

The URL can't pin the version: it is chosen by `protocolVersion` in the
`initialize` request. MCPJam's per-server **Protocol version** dropdown only
offers *Client default*, *Latest (2026-07-28, stateless)* and
*November (2025-11-25, stateful)*. Pick **November** to see the
`initialize` → `notifications/initialized` lifecycle. To send exactly
`2025-06-18`, use the `curl` request above.

## Capabilities

A capability is a feature one side announces during `initialize`. After that, each side
may only use the features the other announced.

| Direction | Announced in | Examples |
|---|---|---|
| Server → client | the `initialize` **response**, `result.capabilities` | `tools`, `resources`, `prompts`, `logging`, `completions` |
| Client → server | the `initialize` **request**, `params.capabilities` | `roots`, `sampling`, `elicitation` |

Our server announces:

```json
{ "logging": {}, "prompts": {"listChanged": true},
  "resources": {"subscribe": false, "listChanged": true},
  "tools": {"listChanged": true}, "completions": {} }
```

`resources.subscribe` is `false`, so `resources/subscribe` is refused (`-32601`). FastMCP
builds this object from what you register: adding a `@mcp.completion` handler is what
makes `completions` appear.

### What was added, and how to test it

| Capability | Code in `server.py` | Test |
|---|---|---|
| `completions` | `@mcp.completion` handler: autocompletes `draft_request`'s `reason` (wedding, medical, vacation, family emergency) | `test_completion.py`, `test_completion_client.py` |
| `logging` | `apply_leave` calls `ctx.info(...)`, and `ctx.warning(...)` when `days > 20` | `test_logging_client.py` |
| elicitation | `apply_leave_confirmed` calls `ctx.elicit(..., response_type=bool)` | `test_elicitation_client.py` |

Start the HTTP server, then run the tests from the repo root:

```powershell
# terminal 1 (from the project root)
.venv\Scripts\python.exe src\mcp_warmup\server.py

# terminal 2 (from the repo root)
python tests/test_completion.py
uv run python tests/test_completion_client.py
uv run python tests/test_logging_client.py
uv run python tests/test_elicitation_client.py
```

Run the FastMCP clients from this folder with `uv run`: `fastmcp` and `mcp_types` are
installed only in this project's venv, not in the repo's root `.venv`. Restart the server after
editing `server.py`: capabilities are read at startup.

**Completion** (a server capability): with the handler, `initialize` lists `completions`
and `completion/complete` for `w` returns `["wedding"]`. Without it, the key is missing and
the call fails with `-32601 Method not found`.

**Elicitation** (a client capability): the server asks the client a question in the middle
of a tool call. The client must announce `elicitation` (FastMCP's `Client` does this when
you pass `elicitation_handler=`). Results of `apply_leave_confirmed`:

| Client | Result |
|---|---|
| no elicitation handler | `Not applied: this client can't ask for confirmation` |
| handler, but the stateless `2026-07-28` protocol | the same fallback: that protocol has no way for the server to ask |
| handler, user accepts and answers yes | `Applied for 2 days from <date>` |
| handler, user accepts and answers no | `Not applied: you answered no` |
| handler, user declines / cancels | `Not applied: you declined` / `Not applied: cancelled` |

FastMCP's `Client` defaults to `mode="auto"`, which negotiates `2026-07-28`. Pass
`mode="legacy"` to force the stateful handshake when you need elicitation.

### Testing logging and elicitation in MCPJam Inspector

1. Connect an **HTTP** server to `http://127.0.0.1:8000/mcp`.
2. In the server's settings, set **Protocol version** to **November (2025-11-25)**. The
   `2026-07-28` protocol can't elicit, and MCPJam marks logging as deprecated there.
3. Turn on the **client capabilities override** with `{"elicitation": {}}`, save, and
   reconnect. The override is only sent during `initialize`.
4. In the JSON-RPC logs, check that `SEND initialize` shows `"elicitation": {}` in
   `params.capabilities`. Example of what it looked like when it worked:

   ```json
   "capabilities": { "elicitation": {}, "roots": {"listChanged": true}, "sampling": {} }
   ```

5. **Logging:** run `apply_leave` (`start = 2026-12-15`, `days = 2`, then `days = 25`). The
   logs show `notifications/message` with an `info` message, and a `warning` for 25 days.
6. **Elicitation:** run `apply_leave_confirmed` with a `start` date. The logs show a
   server-sent `elicitation/create` (`mode: "form"`, with a `requestedSchema`), and MCPJam
   shows a form to accept or decline. Fill in `start`, or the question reads
   `Apply 2 days of leave from ?`.

The client override has nothing for `completions`: that is a server capability and is
already announced. MCPJam's Prompts form didn't visibly send `completion/complete`, so
use the test scripts to exercise it.

## Problems we hit

| Symptom | Cause and fix |
|---|---|
| `Already running asyncio in this thread` | `mcp.run()` ran on import. Keep it under `if __name__ == "__main__":`. |
| `uv run mcp-warmup` fails with `cannot import name 'main'` | `__init__.py` must define `main()`. |
| `bash: ... command not found` after pasting JSON | The JSON goes to a running server, not to the shell. |
| Desktop app doesn't know the server | It reads the config only at startup. Quit fully and reopen; closing the window is not enough. |
| Desktop app can't read the policy | The policy was only a resource. Add a tool for it. |
| `Stopped` next to `claude-desktop` | The app was paused. Run `kill %1`, then start it with `setsid -f` as above. |
| MCPJam: `Connection attempt timed out` with `uv run ...` | The server itself starts fine. Use the venv executable instead: `_08_MCP\mcp-warmup\.venv\Scripts\mcp-warmup.exe`, no arguments. |
| `ModuleNotFoundError: No module named 'mcp_types'` | `uv run` from the repo root used the root `.venv`. Use `uv run --project _08_MCP/mcp-warmup python ...`. |
| New capability or tool doesn't show up | The server read `server.py` at startup. Restart it, then reconnect the client. |
| `ctx.elicit` fails, or the tool says it "can't ask for confirmation" | The client didn't announce `elicitation`, or the connection is `2026-07-28`. Announce it and use `2025-11-25` / `mode="legacy"`. |

## Possible next steps

- Save applications to a database or call a real HR system.
- Add a balance tool, so the model can look up an employee's remaining days.
- Make `resources.subscribe` real: send `notifications/resources/updated` when data changes.
- Try `sampling` (the server asks the client's model to write text) and `roots`.
- Serve the same server over stdio and HTTP from one command-line flag, instead of editing
  the `mcp.run(...)` line at the bottom of `server.py`.

## Install and run

```bash
uv sync                     # development install
uv run mcp-warmup           # stdio server via the console script
uv run python -m mcp_warmup # same thing

uv build                    # builds dist/*.whl and dist/*.tar.gz
uv tool install dist/mcp_warmup-0.1.0-py3-none-any.whl   # install as a tool
```

Logs go to stderr and to `leave_server.log` in the current directory
(set `MCP_WARMUP_LOG_FILE` to change the path).
