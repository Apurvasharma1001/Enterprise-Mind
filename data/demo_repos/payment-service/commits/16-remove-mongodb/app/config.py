from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str = "postgresql+psycopg://payments:payments@localhost:5432/payments"


@lru_cache
def get_settings() -> Settings:
    return Settings()
