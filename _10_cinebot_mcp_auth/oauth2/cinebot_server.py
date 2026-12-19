"""
CINEBOT MCP SERVER -- OAuth 2.1 with Keycloak, through fastmcp's OAuthProxy
==========================================================================

  MCP client ──register + login (PKCE)──► this server (OAuthProxy, :8004)
                                              │ browser → Keycloak login, as ONE confidential
                                              │ client: cinebot-mcp + secret, PKCE forwarded
                                              ▼
                                          Keycloak (realm cinebot) → code → /auth/callback
  MCP client ◄── token from the proxy ──── this server

On every request the proxy looks up the user's Keycloak token and verifies it with
JWTVerifier: signature via Keycloak's JWKS, issuer = the cinebot realm, audience = cinebot-mcp.
Tools then read who the user is (sub, preferred_username) and their realm roles from it.

RUN (Keycloak must be up: oauth2/keycloak → podman compose up -d):
    uv run python cinebot_server.py          # http://localhost:8004/mcp
"""
import logging
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.server.auth import AuthContext
from fastmcp.server.auth.oauth_proxy import OAuthProxy
from fastmcp.server.auth.providers.jwt import JWTVerifier
from fastmcp.server.dependencies import get_access_token
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from config import load_settings
from db import Database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("cinebot")

settings = load_settings()
db = Database(settings.db_path)

# 1) How to check Keycloak's tokens: public keys from JWKS (rotation-safe), right realm, right audience.
token_verifier = JWTVerifier(
    jwks_uri=f"{settings.oidc}/certs",
    issuer=settings.realm_url,
    audience=settings.client_id,
)

# 2) The OAuth proxy: MCP clients do OAuth with THIS server; it logs users in at Keycloak.
auth = OAuthProxy(
    upstream_authorization_endpoint=f"{settings.oidc}/auth",
    upstream_token_endpoint=f"{settings.oidc}/token",
    upstream_revocation_endpoint=f"{settings.oidc}/revoke",
    upstream_client_id=settings.client_id,
    upstream_client_secret=settings.client_secret,
    token_verifier=token_verifier,
    base_url=settings.base_url,              # redirect = {base_url}/auth/callback (allowed in Keycloak)
    forward_pkce=True,                       # Keycloak client requires PKCE S256
    valid_scopes=["openid", "profile", "email"],
    jwt_signing_key=settings.jwt_signing_key,  # stable key -> encrypted OAuth state on disk survives restarts
)

mcp = FastMCP("CineBot", auth=auth)


# ---------------------------------------------------------------------------
# Identity and roles from the verified Keycloak token
# ---------------------------------------------------------------------------
def _roles(token) -> set[str]:
    return set((token.claims or {}).get("realm_access", {}).get("roles", [])) if token else set()


def require_role(role: str):
    """Auth check: the user must have this Keycloak realm role (realm_access.roles)."""
    def check(ctx: AuthContext) -> bool:
        return role in _roles(ctx.token)
    return check


def current_user() -> tuple[str, str]:
    """(sub, username) of the caller. Also records the user on first sight."""
    token = get_access_token()
    claims = (token.claims or {}) if token else {}
    sub = claims.get("sub") or (token.subject if token else None)
    if not sub:
        raise PermissionError("No authenticated user.")
    username = claims.get("preferred_username", sub)
    db.upsert_user(sub, username)
    return sub, username


def audit(tool: str, username: str, detail: str = "") -> None:
    log.info("tool=%s user=%s %s", tool, username, detail)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
@mcp.tool(auth=require_role("user"), description="Show who the signed-in user is, according to their Keycloak token.")
def whoami() -> dict:
    token = get_access_token()
    claims = token.claims or {}
    sub, username = current_user()
    audit("whoami", username)
    return {
        "sub": sub,
        "username": username,
        "email": claims.get("email"),
        "roles": sorted(_roles(token) & {"user", "admin"}),
        "issuer": claims.get("iss"),
        "audience": claims.get("aud"),
        "token_expires_at": claims.get("exp"),
    }


@mcp.tool(auth=require_role("user"),
          description="List the movies now showing, with language, show times and ticket price.")
def list_movies() -> str:
    _, username = current_user()
    audit("list_movies", username)
    lines = [f"- {m['title']} ({m['language']}) | shows: {m['shows'].replace(',', ', ')} | Rs {m['price']}/seat"
             for m in db.movies()]
    return "Now showing:\n" + "\n".join(lines)


@mcp.tool(auth=require_role("user"), description="Book movie seats for the signed-in user. Returns a booking id.")
def book_seats(
    movie_title: Annotated[str, Field(description="Name of the movie")],
    number_of_seat: Annotated[int, Field(ge=1, le=10, description="Seats to book, 1 to 10")],
    preferred_row: Literal["front", "middle", "back"] = "middle",
) -> str:
    sub, username = current_user()
    movie = db.find_movie(movie_title)
    if movie is None:
        return f"'{movie_title}' is not showing. Use list_movies to see what is."
    price = movie["price"] * number_of_seat
    vip = db.is_vip(sub)
    if vip:
        price = int(price * 0.8)
    booking_id = db.create_booking(sub, movie["title"], number_of_seat, preferred_row, price)
    audit("book_seats", username, f"booking={booking_id} movie={movie['title']} seats={number_of_seat}")
    note = " (VIP 20% discount applied)" if vip else ""
    return (f"Booking #{booking_id} confirmed for {username}: {number_of_seat} seat(s) in the "
            f"{preferred_row} row for {movie['title']}. Total Rs {price}{note}.")


@mcp.tool(auth=require_role("user"), description="Cancel one of the signed-in user's bookings by its booking id.")
def cancel_booking(
    booking_id: Annotated[int, Field(description="Booking id returned by book_seats")],
) -> str:
    sub, username = current_user()
    row = db.cancel_booking(booking_id, sub)
    audit("cancel_booking", username, f"booking={booking_id} found={bool(row)}")
    if row is None:
        return f"You have no booking with id {booking_id}."
    return f"Booking #{booking_id} for {row['movie']} ({row['seats']} seat(s)) is cancelled."


@mcp.tool(auth=require_role("user"), description="Show the signed-in user's bookings.")
def my_bookings() -> str:
    sub, username = current_user()
    rows = db.bookings_for(sub)
    audit("my_bookings", username, f"count={len(rows)}")
    if not rows:
        return f"{username} has no bookings."
    return "\n".join(f"#{r['id']}: {r['movie']} | {r['seats']} seat(s), {r['seat_row']} row | Rs {r['price']}"
                     for r in rows)


@mcp.tool(auth=require_role("user"), description="Check the signed-in user's perks (VIP or standard).")
def check_perks() -> str:
    sub, username = current_user()
    audit("check_perks", username)
    if db.is_vip(sub):
        return f"{username} is VIP: free popcorn, lounge access and 20% off every booking."
    return f"{username} is a standard user. Only a CineBot admin can upgrade users to VIP."


@mcp.tool(auth=require_role("admin"), description="Admin only: upgrade a user to VIP by username.")
def upgrade_to_vip(
    username: Annotated[str, Field(description="Keycloak username, e.g. 'sathish'")],
) -> str:
    _, admin = current_user()
    ok = db.set_vip_by_username(username)
    audit("upgrade_to_vip", admin, f"target={username} ok={ok}")
    if not ok:
        return f"No CineBot user '{username}' yet (they must use CineBot once before being upgraded)."
    return f"{username} upgraded to VIP by {admin}."


# ---------------------------------------------------------------------------
# Health check (no auth): for monitoring, load balancers, container health checks
# ---------------------------------------------------------------------------
@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "cinebot-mcp"})


if __name__ == "__main__":
    log.info("CineBot MCP on %s/mcp  (Keycloak realm: %s)", settings.base_url, settings.realm_url)
    mcp.run(transport="http", host=settings.host, port=settings.port)
