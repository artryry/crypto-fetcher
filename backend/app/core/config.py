from functools import lru_cache

from pydantic import HttpUrl, PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: PostgresDsn
    celery_broker_url: RedisDsn
    deribit_base_url: HttpUrl = HttpUrl("https://www.deribit.com/api/v2")
    deribit_timeout_seconds: float = 10.0
    log_level: str = "INFO"
    fetch_expires_seconds: int = 55


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]