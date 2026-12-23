from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(Exception):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_keys: SecretStr = SecretStr("")
    allow_anonymous: bool = False

    index_dir: Path = Path("index")
    index_github_repo: str = ""
    index_github_token: SecretStr = SecretStr("")
    index_refresh_seconds: float = 900

    model_dir: Path = Path("models")

    source_database_url: SecretStr = SecretStr("")
    max_feed_jobs: int = 20_000
    site_url: str = ""

    def accepted_keys(self) -> list[str]:
        return [key.strip() for key in self.api_keys.get_secret_value().split(",") if key.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
