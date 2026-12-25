import os
import re
from functools import lru_cache
from math import isfinite
from pathlib import Path
from urllib.parse import urlencode

from dotenv import load_dotenv
from sqlalchemy.engine import URL

PROJECT_DIR = Path(__file__).resolve().parents[3]

env_file = os.getenv("ENV_FILE")
app_env = os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or "production"

if env_file:
    load_dotenv(env_file)
else:
    env_path = PROJECT_DIR / (".env" if app_env == "development" else f".env.{app_env}")
    load_dotenv(env_path)


def _build_database_url() -> str:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD")
    host = os.getenv("POSTGRES_HOST")
    port = os.getenv("POSTGRES_PORT", "5432")
    database = os.getenv("POSTGRES_DB")
    sslmode = os.getenv("POSTGRES_SSLMODE")
    channel_binding = os.getenv("POSTGRES_CHANNEL_BINDING")

    missing = [
        name
        for name, value in {
            "POSTGRES_USER": user,
            "POSTGRES_PASSWORD": password,
            "POSTGRES_HOST": host,
            "POSTGRES_DB": database,
        }.items()
        if not value
    ]
    if missing:
        raise RuntimeError(f"Missing database configuration: {', '.join(missing)}")

    query_params = {
        key: value
        for key, value in {
            "sslmode": sslmode,
            "channel_binding": channel_binding,
        }.items()
        if value
    }
    query = f"?{urlencode(query_params)}" if query_params else ""

    base_url = URL.create(
        "postgresql+psycopg2",
        username=user,
        password=password,
        host=host,
        port=int(port),
        database=database,
    ).render_as_string(hide_password=False)
    return f"{base_url}{query}"


class Settings:
    database_url: str
    allowed_origins: list[str]
    allowed_origin_regex: str | None
    session_cookie_name: str
    session_expire_hours: int
    session_idle_timeout_minutes: int
    cookie_secure: bool
    cookie_samesite: str
    database_pool_size: int
    database_max_overflow: int
    database_pool_timeout: float
    database_pool_recycle: int

    def __init__(self) -> None:
        self.database_url = _build_database_url()
        self.database_pool_size = int(os.getenv("DB_POOL_SIZE", "5"))
        self.database_max_overflow = int(os.getenv("DB_MAX_OVERFLOW", "0"))
        self.database_pool_timeout = float(os.getenv("DB_POOL_TIMEOUT", "30"))
        self.database_pool_recycle = int(os.getenv("DB_POOL_RECYCLE", "300"))
        if (self.database_pool_size < 1 or self.database_max_overflow < 0 or self.database_pool_recycle < 1
                or not isfinite(self.database_pool_timeout) or self.database_pool_timeout <= 0):
            raise RuntimeError("Database pool capacity and timeouts must be finite and positive; overflow may be zero")
        self.allowed_origins = [
            origin.strip()
            for origin in os.getenv(
                "ALLOWED_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            ).split(",")
            if origin.strip()
        ]
        self.allowed_origin_regex = os.getenv("ALLOWED_ORIGIN_REGEX") or None
        self.session_cookie_name = os.getenv("SESSION_COOKIE_NAME", "zzmes_session")
        self.session_expire_hours = int(os.getenv("SESSION_EXPIRE_HOURS", "12"))
        self.session_idle_timeout_minutes = int(os.getenv("SESSION_IDLE_TIMEOUT_MINUTES", "60"))
        self.cookie_secure = os.getenv("COOKIE_SECURE", "true").lower() in {
            "1",
            "true",
            "yes",
        }
        self.cookie_samesite = os.getenv("COOKIE_SAMESITE", "none").lower()

        if self.cookie_samesite not in {"lax", "strict", "none"}:
            raise RuntimeError("COOKIE_SAMESITE must be lax, strict, or none")

        if self.session_expire_hours < 1 or self.session_idle_timeout_minutes < 1:
            raise RuntimeError("SESSION_EXPIRE_HOURS and SESSION_IDLE_TIMEOUT_MINUTES must be positive")

        if self.allowed_origin_regex:
            re.compile(self.allowed_origin_regex)

    def allows_origin(self, origin: str) -> bool:
        if origin in self.allowed_origins or "*" in self.allowed_origins:
            return True
        return bool(
            self.allowed_origin_regex
            and re.fullmatch(self.allowed_origin_regex, origin)
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
