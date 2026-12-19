"""
CONFIG -- every setting comes from the environment (oauth2/.env), nothing is hard-coded.
Fails at startup with a clear message if something required is missing.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing setting {name}. Put it in {HERE / '.env'} (see .env.example).")
    return value


@dataclass(frozen=True)
class Settings:
    # Keycloak (the identity provider)
    keycloak_url: str
    realm: str
    client_id: str
    client_secret: str
    # This MCP server
    base_url: str           # public URL; must match the client's redirect URI in Keycloak
    host: str
    port: int
    jwt_signing_key: str    # signs the proxy's own tokens + encrypts its stored OAuth state
    db_path: Path

    @property
    def realm_url(self) -> str:
        return f"{self.keycloak_url}/realms/{self.realm}"

    @property
    def oidc(self) -> str:
        return f"{self.realm_url}/protocol/openid-connect"


def load_settings() -> Settings:
    return Settings(
        keycloak_url=os.getenv("KEYCLOAK_URL", "http://localhost:8080").rstrip("/"),
        realm=os.getenv("KEYCLOAK_REALM", "cinebot"),
        client_id=os.getenv("KEYCLOAK_CLIENT_ID", "cinebot-mcp"),
        client_secret=_required("KEYCLOAK_CLIENT_SECRET"),
        base_url=os.getenv("MCP_BASE_URL", "http://localhost:8004").rstrip("/"),
        host=os.getenv("MCP_HOST", "127.0.0.1"),
        port=int(os.getenv("MCP_PORT", "8004")),
        jwt_signing_key=_required("JWT_SIGNING_KEY"),
        db_path=HERE / os.getenv("DB_PATH", "data/cinebot.db"),
    )
