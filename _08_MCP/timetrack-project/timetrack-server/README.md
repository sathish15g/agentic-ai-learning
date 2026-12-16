# TimeTrack

Log billable hours through a browser or through an AI assistant. Both use the
same SQLite database, so they always see the same data.

One FastAPI app exposes:

| Interface | URL | For |
|---|---|---|
| Website | `/` | People |
| REST API | `/api/...` (Swagger at `/docs`) | Programs |
| MCP server | `/mcp` (Streamable HTTP) | AI assistants |

## Project layout

```
timetrack-server/
├── main.py           # FastAPI app, REST API, website and MCP server
├── database.py       # SQLite persistence (shared by all interfaces)
├── static/           # Website: index.html, app.js, style.css
├── pyproject.toml    # Dependencies
└── uv.lock
```

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13.

```bash
uv sync
uv run uvicorn main:app --reload --reload-exclude ".venv"
```

- Website: http://127.0.0.1:8000/
- Swagger: http://127.0.0.1:8000/docs
- MCP endpoint: http://127.0.0.1:8000/mcp

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `TIMETRACK_DB_PATH` | `timetrack.db` next to `database.py` | SQLite file location |

The database is created and seeded with sample data on first start.

## REST API

| Method | Path | Description |
|---|---|---|
| GET | `/api/entries` | All entries, newest first |
| POST | `/api/entries` | Log an entry (`employee_name`, `project`, `entry_date`, `hours`, `description`) |
| GET | `/api/projects` | Projects with logged time |
| GET | `/api/projects/{project}/summary` | Total hours per employee; 404 if none |
| GET | `/api/timesheet/{employee_name}` | Entries; optional `start_date`, `end_date` |

Dates use `YYYY-MM-DD`. Invalid input returns 422.

## MCP server

| Type | Name | Description |
|---|---|---|
| Tool | `log_time` | Log a time entry |
| Tool | `get_timesheet` | One employee's entries, optional date range |
| Tool | `get_project_summary` | Hours per project, by employee |
| Tool | `list_projects` | Projects with logged time |
| Tool | `execute_query_dynamically` | Read-only SQL; writes are rejected |
| Resource | `timesheet://projects` | Known project names |
| Resource | `timesheet://schema` | Table schema, for writing SQL |
| Prompt | `generate_weekly_report` | Structured weekly hours report |

### Try it

Inspector (needs Node.js):

```bash
uv run fastmcp dev main.py
```

Raw HTTP with `curl`, with the app running (bash or Git Bash; in PowerShell use
`curl.exe` and single-quote the JSON). The trailing slash in `/mcp/` matters.

```bash
URL=http://127.0.0.1:8000/mcp/
HDR=(-H "Content-Type: application/json" -H "Accept: application/json, text/event-stream")

# 1. Initialize and capture the session id from the response header
SID=$(curl -si -X POST $URL "${HDR[@]}" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1.0"}}}' \
  | grep -i '^mcp-session-id' | cut -d' ' -f2 | tr -d '\r')

# 2. Confirm initialization (returns 202, no body)
curl -s -X POST $URL "${HDR[@]}" -H "Mcp-Session-Id: $SID" \
  -d '{"jsonrpc":"2.0","method":"notifications/initialized"}'
```

Then, reusing `$SID`:

```bash
# List tools
curl -s -X POST $URL "${HDR[@]}" -H "Mcp-Session-Id: $SID" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

# Call a tool
curl -s -X POST $URL "${HDR[@]}" -H "Mcp-Session-Id: $SID" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_project_summary","arguments":{"project":"Website Redesign"}}}'

# Call a tool that writes
curl -s -X POST $URL "${HDR[@]}" -H "Mcp-Session-Id: $SID" \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"log_time","arguments":{"employee_name":"Asha Patel","project":"Internal Tools","entry_date":"2026-09-11","hours":2.5,"description":"Code review"}}}'

# Read a resource
curl -s -X POST $URL "${HDR[@]}" -H "Mcp-Session-Id: $SID" \
  -d '{"jsonrpc":"2.0","id":5,"method":"resources/read","params":{"uri":"timesheet://projects"}}'

# Read the schema resource
curl -s -X POST $URL "${HDR[@]}" -H "Mcp-Session-Id: $SID" \
  -d '{"jsonrpc":"2.0","id":6,"method":"resources/read","params":{"uri":"timesheet://schema"}}'

# Get a prompt
curl -s -X POST $URL "${HDR[@]}" -H "Mcp-Session-Id: $SID" \
  -d '{"jsonrpc":"2.0","id":7,"method":"prompts/get","params":{"name":"generate_weekly_report","arguments":{"employee_name":"Asha Patel","week_start":"2026-09-08"}}}'
```

Responses arrive as server-sent events: look for the `data:` line, which holds
the JSON-RPC result. Use `resources/list` and `prompts/list` to discover more.

### Claude Desktop

```json
{
  "mcpServers": {
    "timetrack": { "url": "http://127.0.0.1:8000/mcp" }
  }
}
```

## Design notes

- `mcp.http_app(path="/")` plus `app.mount("/mcp", ...)`. Using `/mcp` in both
  places would produce `/mcp/mcp`.
- `FastAPI(lifespan=mcp_app.lifespan)` must be set at construction, or MCP
  sessions never start.
- `execute_query` opens SQLite in read-only mode, so the SQL tool cannot modify
  data.

## Deploying the MCP server (Prefect Horizon)

1. Put `main.py`, `database.py`, `pyproject.toml` and `uv.lock` in a clean
   GitHub repository (Horizon builds exactly what is in the repo).
2. Sign in at https://horizon.prefect.io with GitHub and select the repository.
3. Set the entrypoint to `main.py:mcp`.
4. If the host filesystem is read-only, set `TIMETRACK_DB_PATH=/tmp/timetrack.db`.
   Data in `/tmp` is not persistent across restarts.

Horizon serves only the MCP piece. To host the website too, deploy the whole
app to a general host and run the `uvicorn` command above.
