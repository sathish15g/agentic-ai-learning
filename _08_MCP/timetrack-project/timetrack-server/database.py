"""SQLite persistence layer for TimeTrack.

Shared by the REST API, the website and the MCP server, so all three always
see the same data.

The database file defaults to ``timetrack.db`` next to this module. Override
it with the ``TIMETRACK_DB_PATH`` environment variable. If the code directory is
read-only (as on most hosts), it falls back to the system temp directory.
"""

import os
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path


def _default_db_path() -> Path:
    """Env override, else next to the code, else the temp dir (read-only hosts)."""
    if override := os.environ.get("TIMETRACK_DB_PATH"):
        return Path(override)
    code_dir = Path(__file__).parent
    if os.access(code_dir, os.W_OK):
        return code_dir / "timetrack.db"
    return Path(tempfile.gettempdir()) / "timetrack.db"


DB_PATH = _default_db_path()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS time_entries (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_name TEXT NOT NULL,
    project       TEXT NOT NULL,
    entry_date    TEXT NOT NULL,
    hours         REAL NOT NULL,
    description   TEXT NOT NULL DEFAULT ''
)
"""

_SEED_ENTRIES = [
    ("Asha Patel", "Website Redesign", "2026-09-08", 6.5, "Homepage layout"),
    ("Asha Patel", "Website Redesign", "2026-09-09", 7.0, "Mobile responsive fixes"),
    ("Asha Patel", "Client Onboarding", "2026-09-10", 3.0, "Kickoff call + notes"),
    ("Rahul Mehta", "Website Redesign", "2026-09-08", 5.5, "API integration"),
    ("Rahul Mehta", "Internal Tools", "2026-09-09", 8.0, "Dashboard bug fixes"),
]

_INSERT = (
    "INSERT INTO time_entries (employee_name, project, entry_date, hours, description) "
    "VALUES (?, ?, ?, ?, ?)"
)


@contextmanager
def _connect(read_only: bool = False) -> Iterator[sqlite3.Connection]:
    """Open a connection that commits on success, rolls back on error, always closes."""
    if read_only:
        conn = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    with closing(conn):
        with conn:  # transaction: commit or rollback
            yield conn


def _validate_date(value: str) -> None:
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Invalid date '{value}'; expected YYYY-MM-DD") from None


def init_db() -> None:
    """Create the table and seed sample data if it is empty."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(_SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM time_entries").fetchone()[0] == 0:
            conn.executemany(_INSERT, _SEED_ENTRIES)


def list_all_entries() -> list[dict]:
    """Every entry, newest first."""
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM time_entries ORDER BY entry_date DESC, id DESC")
        return [dict(r) for r in rows]


def log_time(
    employee_name: str, project: str, entry_date: str, hours: float, description: str = ""
) -> dict:
    """Record a new entry and return it. Raises ValueError on invalid input."""
    if hours <= 0:
        raise ValueError("hours must be a positive number")
    _validate_date(entry_date)
    with _connect() as conn:
        cursor = conn.execute(_INSERT, (employee_name, project, entry_date, hours, description))
        row = conn.execute("SELECT * FROM time_entries WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return dict(row)


def get_timesheet(
    employee_name: str, start_date: str | None = None, end_date: str | None = None
) -> list[dict]:
    """One employee's entries, optionally limited to a date range (inclusive)."""
    query = "SELECT * FROM time_entries WHERE employee_name = ?"
    params: list = [employee_name]
    if start_date:
        _validate_date(start_date)
        query += " AND entry_date >= ?"
        params.append(start_date)
    if end_date:
        _validate_date(end_date)
        query += " AND entry_date <= ?"
        params.append(end_date)
    with _connect() as conn:
        return [dict(r) for r in conn.execute(query + " ORDER BY entry_date", params)]


def list_projects() -> list[str]:
    """Every project with at least one entry."""
    with _connect() as conn:
        rows = conn.execute("SELECT DISTINCT project FROM time_entries ORDER BY project")
        return [r["project"] for r in rows]


def get_project_summary(project: str) -> dict:
    """Total hours for a project, broken down by employee. Raises ValueError if none."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT employee_name, SUM(hours) AS total_hours FROM time_entries "
            "WHERE project = ? GROUP BY employee_name ORDER BY employee_name",
            (project,),
        ).fetchall()
    if not rows:
        raise ValueError(f"No time logged against project '{project}'")
    by_employee = {r["employee_name"]: r["total_hours"] for r in rows}
    return {
        "project": project,
        "total_hours": sum(by_employee.values()),
        "by_employee": by_employee,
    }


def execute_query(query: str, params: list | None = None) -> list[dict]:
    """Run an arbitrary SQL query on a read-only connection; writes are rejected."""
    with _connect(read_only=True) as conn:
        return [dict(r) for r in conn.execute(query, params or [])]
