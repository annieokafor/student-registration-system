from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from limits import parse_many
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).parent


class Settings(BaseSettings):
    # Values come from real environment variables first, then from .env next to this file.
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Required: the app refuses to start without APP_SECRET_KEY. It signs the JWTs, so it must be long and random.
    app_secret_key: str = Field(min_length=32)
    # Only HMAC algorithms: the tokens are signed and checked with the shared APP_SECRET_KEY.
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)

    database_url: str = f"sqlite:///{(BASE_DIR / 'app.db').as_posix()}"

    upload_dir: Path = BASE_DIR / "uploads"
    max_avatar_bytes: int = Field(default=2 * 1024 * 1024, gt=0)
    max_assignment_bytes: int = Field(default=10 * 1024 * 1024, gt=0)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Comma-separated browser origins allowed to call the API, e.g. "https://app.uni.edu,http://localhost:3000".
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:5500"

    # Rate limits use the `limits` notation; several windows are separated by ";".
    rate_limit_storage_uri: str = "memory://"
    rate_limit_login: str = "20/minute;200/hour"            # per client IP; generous because a campus shares IPs
    rate_limit_register: str = "30/hour"                    # per client IP
    rate_limit_resend_ip: str = "5/hour"                    # per client IP
    rate_limit_resend_email: str = "3/hour"                 # verification emails per target address

    email_backend: Literal["log"] = "log"                   # "log" writes emails to the server log; SMTP later
    email_from: str = "no-reply@example.edu"
    public_base_url: str = "http://localhost:8000"          # used to build the links in emails
    email_verification_expire_hours: int = Field(default=24, gt=0)

    @field_validator("cors_origins")
    @classmethod
    def check_cors_origins(cls, value: str) -> str:
        for origin in (part.strip() for part in value.split(",") if part.strip()):
            if "*" in origin:
                raise ValueError("CORS_ORIGINS must list exact origins; '*' is not allowed")
            parts = urlsplit(origin)
            if parts.scheme not in ("http", "https") or not parts.netloc or parts.path or parts.query or parts.fragment:
                raise ValueError(f"not a valid origin (scheme://host[:port], no path or trailing slash): {origin!r}")
        return value

    @field_validator("rate_limit_login", "rate_limit_register", "rate_limit_resend_ip", "rate_limit_resend_email")
    @classmethod
    def check_rate_limit(cls, value: str) -> str:
        try:
            parse_many(value)
        except ValueError as exc:
            raise ValueError(f"not a valid rate limit, e.g. '20/minute;200/hour': {value!r}") from exc
        return value

    @field_validator("public_base_url")
    @classmethod
    def check_base_url(cls, value: str) -> str:
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError(f"PUBLIC_BASE_URL must be an http(s) URL: {value!r}")
        return value.rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        return [part.strip() for part in self.cors_origins.split(",") if part.strip()]


settings = Settings()
