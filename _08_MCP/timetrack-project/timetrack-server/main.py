"""TimeTrack: one application, two front doors onto the same SQLite database.

1. A website and REST API  -> http://127.0.0.1:8000/  (docs at /docs)
2. An MCP server           -> http://127.0.0.1:8000/mcp  (Streamable HTTP)

Run:
    uv run uvicorn main:app --reload --reload-exclude ".venv"

Inspect the MCP server:
    uv run fastmcp dev main.py

Deployment entrypoint for MCP hosts (for example Prefect Horizon): ``main.py:mcp``
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastmcp import FastMCP
from pydantic import BaseModel

import database as db

STATIC_DIR = Path(__file__).parent / "static"

db.init_db()


# --------------------------------------------------------------------------
# MCP server (built first: its lifespan is needed by the FastAPI app)
# --------------------------------------------------------------------------
mcp = FastMCP("TimeTrack")


@mcp.tool
def log_time(
    employee_name: str, project: str, entry_date: str, hours: float, description: str = ""
) -> dict:
    """Log a time entry. entry_date must be YYYY-MM-DD. Shows up on the website immediately."""
    return db.log_time(employee_name, project, entry_date, hours, description)


@mcp.tool
def get_timesheet(employee_name: str, start_date: str = "", end_date: str = "") -> list[dict]:
    """Get one employee's logged entries, optionally filtered to a date range (YYYY-MM-DD)."""
    return db.get_timesheet(employee_name, start_date or None, end_date or None)


@mcp.tool
def get_project_summary(project: str) -> dict:
    """Get total hours logged against a project, broken down by employee."""
    return db.get_project_summary(project)


@mcp.tool
def list_projects() -> list[str]:
    """List every project that has at least one logged time entry."""
    return db.list_projects()


@mcp.tool
def execute_query_dynamically(query: str, params: list | None = None) -> list[dict]:
    """Run a read-only SQL query (writes are rejected). Read timesheet://schema first."""
    return db.execute_query(query, params)


@mcp.resource("timesheet://projects")
def known_projects() -> list[str]:
    """The current set of projects with logged time, for consistent naming."""
    return db.list_projects()


@mcp.resource("timesheet://schema")
def get_schema() -> dict:
    """The database schema, for writing SQL with execute_query_dynamically."""
    return {
        "tables": {
            "time_entries": {
                "columns": {
                    "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
                    "employee_name": "TEXT NOT NULL",
                    "project": "TEXT NOT NULL",
                    "entry_date": "TEXT NOT NULL (YYYY-MM-DD)",
                    "hours": "REAL NOT NULL",
                    "description": "TEXT NOT NULL DEFAULT ''",
                }
            }
        }
    }


@mcp.prompt
def generate_weekly_report(employee_name: str, week_start: str) -> str:
    """Guides the AI to build a structured weekly hours report from this server's tools."""
    return f"""Build a weekly report for {employee_name}, starting {week_start}.

1. Call get_timesheet with employee_name='{employee_name}', start_date='{week_start}'
2. Group the results by project
3. Present it as:
   {employee_name} -- Week of {week_start}
   [Project]: <total hours for that project>h
   Total: <sum of all hours>h

If no entries are found for that week, say so plainly instead of inventing data.
"""


# path="/" because app.mount("/mcp", ...) below already adds the prefix;
# setting both would produce /mcp/mcp.
mcp_app = mcp.http_app(path="/")


# --------------------------------------------------------------------------
# FastAPI app: REST API + website
# --------------------------------------------------------------------------
# The MCP lifespan must be passed at construction, or MCP sessions never start.
app = FastAPI(
    title="TimeTrack",
    description="Time tracking with a REST API, a website and an MCP server.",
    version="1.0.0",
    lifespan=mcp_app.lifespan,
)


class NewEntry(BaseModel):
    employee_name: str
    project: str
    entry_date: str  # YYYY-MM-DD
    hours: float
    description: str = ""


@app.get("/api/entries")
def api_list_entries():
    """All time entries, newest first."""
    return db.list_all_entries()


@app.post("/api/entries", status_code=201)
def api_log_entry(entry: NewEntry):
    """Log a time entry."""
    try:
        return db.log_time(**entry.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/projects")
def api_list_projects():
    """Projects with at least one logged entry."""
    return db.list_projects()


@app.get("/api/projects/{project}/summary")
def api_project_summary(project: str):
    """Total hours for a project, by employee."""
    try:
        return db.get_project_summary(project)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/timesheet/{employee_name}")
def api_get_timesheet(employee_name: str, start_date: str | None = None, end_date: str | None = None):
    """One employee's entries, optionally limited to a date range."""
    try:
        return db.get_timesheet(employee_name, start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/", include_in_schema=False)
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/mcp", mcp_app)


if __name__ == "__main__":
    mcp.run()
