"""Application settings, read from environment variables or the root .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    # The .env file is shared with Docker Compose, so unknown keys are ignored.
    # Without hide_input_in_errors, a message about one wrong setting would show the
    # others too, passwords and keys included.
    model_config = SettingsConfigDict(
        env_file=REPOSITORY_ROOT / ".env", extra="ignore", hide_input_in_errors=True
    )

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5433
    postgres_db: str
    postgres_user: str
    # SecretStr is masked when settings are printed or logged.
    postgres_password: SecretStr

    # Optional: only the football-data.org import needs it.
    football_data_api_key: SecretStr | None = None

    @field_validator("football_data_api_key", mode="before")
    @classmethod
    def empty_key_means_missing(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def database_url(self) -> URL:
        # URL.create escapes special characters in the password.
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
