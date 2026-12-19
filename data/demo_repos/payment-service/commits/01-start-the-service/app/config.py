from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    mongo_url: str = "mongodb://localhost:27017"
    mongo_database: str = "payments"


@lru_cache
def get_settings() -> Settings:
    return Settings()
