from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Values come from real environment variables first, then from .env next to this file.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_secret_key: str  # required: the app refuses to start without APP_SECRET_KEY
    database_url: str = f"sqlite:///{(Path(__file__).parent / 'app.db').as_posix()}"


settings = Settings()
