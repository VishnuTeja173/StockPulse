"""Application settings, read once from the environment (and backend/.env)."""
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"
DEV_JWT_SECRET = "dev-only-insecure-secret-change-me"
# Environment variables that cloud hosts set on every instance.
HOST_MARKERS = ("RENDER", "RENDER_SERVICE_ID", "VERCEL", "FLY_APP_NAME", "SPACE_ID", "K_SERVICE", "DYNO")
_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    # `ENV` is accepted as an alias because older .env files and deploy configs used it.
    app_env: str = Field(default="development", validation_alias=AliasChoices("APP_ENV", "ENV"))
    database_url: str = Field(default=f"sqlite:///{(BACKEND_DIR / 'stockpulse.db').as_posix()}")
    jwt_secret_key: str = Field(default="")
    jwt_ttl_minutes: int = Field(default=60 * 24 * 7)
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-flash-latest")
    cors_allowed_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    scheduler_enabled: bool = Field(default=True)
    bootstrap_ipo_data: bool = Field(default=True)
    log_level: str = Field(default="INFO")
    http_timeout_seconds: float = Field(default=10.0)
    vapid_public_key: str = Field(default="")
    vapid_private_key: str = Field(default="")
    vapid_subject: str = Field(default="mailto:admin@example.com")
    # Trading agent (Claude). Without a key the agent still tracks setups and writes rule-based notes.
    anthropic_api_key: str = Field(default="")
    agent_model: str = Field(default="claude-opus-5-5")
    agent_enabled: bool = Field(default=True)
    agent_daily_call_cap: int = Field(default=30, ge=0, description="Max Claude calls per day (cost guard)")
    agent_review_minutes: int = Field(default=15, ge=5, le=60, description="How often new candidates are reviewed")

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in ("production", "prod")

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def is_hosted(self) -> bool:
        return any(os.environ.get(name) for name in HOST_MARKERS)

    @property
    def effective_jwt_secret(self) -> str:
        """The configured secret; on a cloud host without one, a per-process random secret (sessions
        end on restart) rather than the public development key, which would let anyone forge tokens."""
        if self.jwt_secret_key:
            return self.jwt_secret_key
        return _EPHEMERAL_SECRET if self.is_hosted else DEV_JWT_SECRET

    def validate_for_startup(self) -> None:
        """Fail fast on unsafe production configuration."""
        if self.is_production and not self.jwt_secret_key:
            raise RuntimeError("JWT_SECRET_KEY must be set when APP_ENV=production")
        if self.is_production and self.jwt_secret_key == DEV_JWT_SECRET:
            raise RuntimeError("JWT_SECRET_KEY must not use the development default in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
