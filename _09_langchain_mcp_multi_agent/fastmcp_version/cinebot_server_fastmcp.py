"""
CINEBOT MCP SERVER -- standalone FastMCP version
================================================
Same tools as ../cinebot_server.py, but built with the standalone
`fastmcp` package instead of the FastMCP copy inside the official `mcp` SDK.

What is different from the `mcp` SDK version
--------------------------------------------
* Import:     from fastmcp import FastMCP          (not mcp.server.fastmcp)
* Host/port:  passed to mcp.run(...), not to FastMCP(...)
* Transport:  "http" is the name for Streamable HTTP ("streamable-http" also works)
* CLI:        `fastmcp run` / `fastmcp dev` exist for this package
Tool code (decorators, type hints, Annotated + Field) is the same.

SETUP (once):  uv add fastmcp        # or: uv run --with fastmcp ...
RUN:           uv run python cinebot_server_fastmcp.py
URL:           http://127.0.0.1:8002/mcp      (port 8002, so it can run next to the SDK one)
"""
from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import Field

mcp = FastMCP("CineBot")

# In-memory "database": lives as long as the server process does.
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
    mcp.run(transport="http", host="127.0.0.1", port=8002)
