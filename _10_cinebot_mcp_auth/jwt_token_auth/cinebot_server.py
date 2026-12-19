"""
CINEBOT MCP SERVER -- with bearer (JWT) authentication
======================================================
Every HTTP request must carry   Authorization: Bearer <JWT>
  1. JWTVerifier checks the token: signature (public key), expiry, issuer, audience.
     Missing or invalid token -> 401, before any tool runs.
  2. Each tool says which scope it needs (require_scopes). Missing scope -> denied.
  3. Tools read WHO the caller is from the token (sub claim), so there is no
     user_name argument: the model cannot book as somebody else.

RUN:
    uv run python make_tokens.py      # once: keys + test tokens
    uv run python cinebot_server.py   # http://127.0.0.1:8003/mcp
"""
from pathlib import Path
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.server.auth import require_scopes
from fastmcp.server.auth.providers.jwt import JWTVerifier
from fastmcp.server.dependencies import get_access_token
from pydantic import Field

from make_tokens import AUDIENCE, ISSUER

PUBLIC_KEY = Path(__file__).with_name("keys").joinpath("public_key.pem").read_text()

verifier = JWTVerifier(public_key=PUBLIC_KEY, issuer=ISSUER, audience=AUDIENCE)
mcp = FastMCP("CineBot", auth=verifier)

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


def current_user() -> str:
    """The caller's user id, taken from the verified token's `sub` claim."""
    token = get_access_token()
    if token is None or not token.subject:
        raise PermissionError("No authenticated user.")
    return token.subject


def _find_movie(title: str) -> str | None:
    """Match 'Jailer2', 'jailer 2', 'JAILER 2' ... to a key in MOVIES."""
    wanted = title.lower().replace(" ", "")
    for key in MOVIES:
        if key.replace(" ", "") == wanted:
            return key
    return None


@mcp.tool(auth=require_scopes("user"),
          description="List the movies now showing, with language, show times and ticket price.")
def list_movies() -> str:
    lines = [
        f"- {title.title()} ({m['language']}) | shows: {', '.join(m['shows'])} | Rs {m['price']}/seat"
        for title, m in MOVIES.items()
    ]
    return "Now showing:\n" + "\n".join(lines)


@mcp.tool(auth=require_scopes("user"),
          description="Book movie seats for the signed-in user. Returns a booking id.")
def book_seats(
    movie_title: Annotated[str, Field(description="Name of the movie")],
    number_of_seat: Annotated[int, Field(ge=1, le=10, description="Seats to book, 1 to 10")],
    preferred_row: Literal["front", "middle", "back"] = "middle",
) -> str:
    global _next_booking_id
    user = current_user()
    key = _find_movie(movie_title)
    if key is None:
        return f"'{movie_title}' is not showing. Use list_movies to see what is."

    price = MOVIES[key]["price"] * number_of_seat
    vip = user in VIP_USERS
    if vip:
        price = int(price * 0.8)  # VIP perk: 20% off

    booking_id = _next_booking_id
    _next_booking_id += 1
    BOOKINGS[booking_id] = {
        "user": user, "movie": key.title(), "seats": number_of_seat,
        "row": preferred_row, "price": price,
    }
    vip_note = " (VIP 20% discount applied)" if vip else ""
    return (f"Booking #{booking_id} confirmed for {user}: {number_of_seat} seat(s) in the "
            f"{preferred_row} row for {key.title()}. Total Rs {price}{vip_note}.")


@mcp.tool(auth=require_scopes("user"),
          description="Cancel one of the signed-in user's bookings by its booking id.")
def cancel_booking(
    booking_id: Annotated[int, Field(description="Booking id returned by book_seats")],
) -> str:
    user = current_user()
    booking = BOOKINGS.get(booking_id)
    if booking is None or booking["user"] != user:   # can't cancel someone else's booking
        return f"You have no booking with id {booking_id}."
    del BOOKINGS[booking_id]
    return f"Booking #{booking_id} for {booking['movie']} ({booking['seats']} seat(s)) is cancelled."


@mcp.tool(auth=require_scopes("user"), description="Show the signed-in user's bookings.")
def my_bookings() -> str:
    user = current_user()
    mine = [(bid, b) for bid, b in BOOKINGS.items() if b["user"] == user]
    if not mine:
        return f"{user} has no bookings."
    return "\n".join(
        f"#{bid}: {b['movie']} | {b['seats']} seat(s), {b['row']} row | Rs {b['price']}" for bid, b in mine
    )


@mcp.tool(auth=require_scopes("user"), description="Check the signed-in user's perks (VIP or standard).")
def check_perks() -> str:
    user = current_user()
    if user in VIP_USERS:
        return f"{user} is VIP: free popcorn, lounge access and 20% off every booking."
    return f"{user} is a standard user, no perks. Ask an admin to upgrade you to VIP."


@mcp.tool(auth=require_scopes("admin"), description="Admin only: upgrade a user to VIP.")
def upgrade_to_vip(
    user_id: Annotated[str, Field(description="User id to upgrade, e.g. 'sathish'")],
) -> str:
    VIP_USERS.add(user_id.strip().lower())
    return f"{user_id} upgraded to VIP by {current_user()}."


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8003)
