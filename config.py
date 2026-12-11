from pathlib import Path
from typing import Literal

from pydantic import Field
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


settings = Settings()
