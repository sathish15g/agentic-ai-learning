"""
DB -- SQLite storage for CineBot (replaces the in-memory globals).
Data survives server restarts. Swap the connection for Postgres later without touching the tools.

Users are identified by Keycloak's `sub` (a UUID that never changes); the username is
kept only for display and for admins who look people up by name.
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

MOVIES = [
    ("Jailer 2", "Tamil", "10:00,14:30,19:00", 180),
    ("Leo", "Tamil", "11:00,18:00", 150),
    ("Kantara 2", "Kannada", "12:00,21:00", 160),
    ("Pushpa 3", "Telugu", "09:30,16:00,22:00", 200),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS movies (
    title     TEXT PRIMARY KEY,
    language  TEXT NOT NULL,
    shows     TEXT NOT NULL,
    price     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS users (          -- filled the first time a user calls a tool
    sub        TEXT PRIMARY KEY,            -- Keycloak user id (stable)
    username   TEXT NOT NULL,
    is_vip     INTEGER NOT NULL DEFAULT 0,
    first_seen TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS bookings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_sub   TEXT NOT NULL REFERENCES users(sub),
    movie      TEXT NOT NULL REFERENCES movies(title),
    seats      INTEGER NOT NULL CHECK (seats BETWEEN 1 AND 10),
    seat_row   TEXT NOT NULL CHECK (seat_row IN ('front', 'middle', 'back')),
    price      INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)
            c.executemany("INSERT OR IGNORE INTO movies VALUES (?, ?, ?, ?)", MOVIES)
            # start booking ids at 101, like the earlier versions
            if c.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0:
                c.execute("INSERT OR REPLACE INTO sqlite_sequence(name, seq) VALUES ('bookings', 100)")

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # --- users -------------------------------------------------------------
    def upsert_user(self, sub: str, username: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO users(sub, username) VALUES (?, ?) "
                "ON CONFLICT(sub) DO UPDATE SET username = excluded.username",
                (sub, username),
            )

    def is_vip(self, sub: str) -> bool:
        with self._conn() as c:
            row = c.execute("SELECT is_vip FROM users WHERE sub = ?", (sub,)).fetchone()
            return bool(row and row["is_vip"])

    def set_vip_by_username(self, username: str) -> bool:
        with self._conn() as c:
            cur = c.execute("UPDATE users SET is_vip = 1 WHERE lower(username) = lower(?)", (username,))
            return cur.rowcount > 0

    # --- movies ------------------------------------------------------------
    def movies(self) -> list[sqlite3.Row]:
        with self._conn() as c:
            return c.execute("SELECT * FROM movies ORDER BY title").fetchall()

    def find_movie(self, title: str) -> sqlite3.Row | None:
        wanted = title.lower().replace(" ", "")
        return next((m for m in self.movies() if m["title"].lower().replace(" ", "") == wanted), None)

    # --- bookings ----------------------------------------------------------
    def create_booking(self, sub: str, movie: str, seats: int, row: str, price: int) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO bookings(user_sub, movie, seats, seat_row, price) VALUES (?, ?, ?, ?, ?)",
                (sub, movie, seats, row, price),
            )
            return cur.lastrowid

    def bookings_for(self, sub: str) -> list[sqlite3.Row]:
        with self._conn() as c:
            return c.execute("SELECT * FROM bookings WHERE user_sub = ? ORDER BY id", (sub,)).fetchall()

    def cancel_booking(self, booking_id: int, sub: str) -> sqlite3.Row | None:
        """Delete only if the booking belongs to this user."""
        with self._conn() as c:
            row = c.execute("SELECT * FROM bookings WHERE id = ? AND user_sub = ?", (booking_id, sub)).fetchone()
            if row:
                c.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
            return row
