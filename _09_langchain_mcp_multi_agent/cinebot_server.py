"""
CINEBOT MCP SERVER
==================
The movie-booking tools from revision-langchain.ipynb, moved out of the
notebook and served over MCP so any client (LangChain, Claude, curl ...)
can use them.

What changed compared to the notebook version
---------------------------------------------
* In the notebook, "is the user VIP?" lived in the LangGraph agent state
  (CineState + ToolRuntime + Command). An MCP server cannot see the
  client's agent state, so the server keeps its OWN state here: simple
  in-memory dicts keyed by user name.
* In the notebook the user name came from ToolRuntime[UserContext].
  Over MCP the tool only receives its arguments, so user_name is now a
  normal argument (the client puts it in the system prompt).
* Booking validation (1-10 seats, front/middle/back) is the same as the
  notebook's Pydantic models, expressed as typed, annotated arguments.

RUN (from the repo root, using the project venv):
    .venv/Scripts/python.exe _09_langchain_mcp_multi_agent/cinebot_mcp_server.py

It listens on http://127.0.0.1:8001/mcp  (Streamable HTTP transport).
"""
import logging
import sys
from typing import Annotated, Literal

from pydantic import Field
from mcp.server.fastmcp import FastMCP


class _IgnoreWindowsConnectionReset(logging.Filter):
    """Hide a harmless Windows asyncio traceback.

    When a client disconnects, Windows' Proactor event loop sometimes logs
    'ConnectionResetError: [WinError 10054]' while closing the socket.
    The request already succeeded; this only removes the log noise.
    """
    def filter(self, record: logging.LogRecord) -> bool:
        exc = record.exc_info[1] if record.exc_info else None
        return not isinstance(exc, ConnectionResetError)


if sys.platform == "win32":
    logging.getLogger("asyncio").addFilter(_IgnoreWindowsConnectionReset())

mcp = FastMCP("CineBot", host="127.0.0.1", port=8001)

# ---------------------------------------------------------------------------
# In-memory "database". It lives as long as the server process does.
# ---------------------------------------------------------------------------
MOVIES = {
    "jailer 2": {"language": "Tamil", "shows": ["10:00", "14:30", "19:00"], "price": 180},
    "leo": {"language": "Tamil", "shows": ["11:00", "18:00"], "price": 150},
    "kantara 2": {"language": "Kannada", "shows": ["12:00", "21:00"], "price": 160},
    "pushpa 3": {"language": "Telugu", "shows": ["09:30", "16:00", "22:00"], "price": 200},
}
VIP_USERS: set[str] = set()
BOOKINGS: dict[int, dict] = {}
_next_booking_id = 101


def _find_movie(title: str) -> str | None:
    """Match 'Jailer2', 'jailer 2', 'JAILER 2' ... to a key in MOVIES."""
    wanted = title.lower().replace(" ", "")
    for key in MOVIES:
        if key.replace(" ", "") == wanted:
            return key
    return None


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
@mcp.tool(description="List the movies now showing, with language, show times and ticket price.")
def list_movies() -> str:
    lines = [
        f"- {title.title()} ({m['language']}) | shows: {', '.join(m['shows'])} | Rs {m['price']}/seat"
        for title, m in MOVIES.items()
    ]
    return "Now showing:\n" + "\n".join(lines)


@mcp.tool(description="Book movie seats for a user. Returns a booking id.")
def book_seats(
    user_name: Annotated[str, Field(description="Name of the user making the booking")],
    movie_title: Annotated[str, Field(description="Name of the movie")],
    number_of_seat: Annotated[int, Field(ge=1, le=10, description="Seats to book, 1 to 10")],
    preferred_row: Literal["front", "middle", "back"] = "middle",
) -> str:
    global _next_booking_id
    key = _find_movie(movie_title)
    if key is None:
        return f"'{movie_title}' is not showing. Use list_movies to see what is."

    price = MOVIES[key]["price"] * number_of_seat
    vip = user_name.strip().lower() in VIP_USERS
    if vip:
        price = int(price * 0.8)  # VIP perk: 20% off

    booking_id = _next_booking_id
    _next_booking_id += 1
    BOOKINGS[booking_id] = {
        "user": user_name, "movie": key.title(), "seats": number_of_seat,
        "row": preferred_row, "price": price,
    }
    vip_note = " (VIP 20% discount applied)" if vip else ""
    return (f"Booking #{booking_id} confirmed: {number_of_seat} seat(s) in the {preferred_row} row "
            f"for {key.title()}, booked by {user_name}. Total Rs {price}{vip_note}.")


@mcp.tool(description="Cancel an existing booking by its booking id.")
def cancel_booking(
    booking_id: Annotated[int, Field(description="Booking id returned by book_seats")],
) -> str:
    booking = BOOKINGS.pop(booking_id, None)
    if booking is None:
        return f"No booking found with id {booking_id}."
    return f"Booking #{booking_id} for {booking['movie']} ({booking['seats']} seat(s)) is cancelled."


@mcp.tool(description="Show all current bookings of a user.")
def my_bookings(
    user_name: Annotated[str, Field(description="Name of the user")],
) -> str:
    mine = [(bid, b) for bid, b in BOOKINGS.items() if b["user"].lower() == user_name.strip().lower()]
    if not mine:
        return f"{user_name} has no bookings."
    return "\n".join(
        f"#{bid}: {b['movie']} | {b['seats']} seat(s), {b['row']} row | Rs {b['price']}" for bid, b in mine
    )


@mcp.tool(description="Check the perks a user gets (VIP or standard).")
def check_perks(
    user_name: Annotated[str, Field(description="Name of the user")],
) -> str:
    if user_name.strip().lower() in VIP_USERS:
        return f"{user_name} is VIP: free popcorn, lounge access and 20% off every booking."
    return f"{user_name} is a standard user, no perks in this category. Upgrade to VIP to enjoy perks."


@mcp.tool(description="Upgrade a user to VIP.")
def upgrade_to_vip(
    user_name: Annotated[str, Field(description="Name of the user")],
) -> str:
    VIP_USERS.add(user_name.strip().lower())
    return f"{user_name} upgraded to VIP."


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
