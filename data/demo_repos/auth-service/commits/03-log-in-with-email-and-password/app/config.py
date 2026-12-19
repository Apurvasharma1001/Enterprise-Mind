from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str = "postgresql+psycopg://auth:auth@localhost:5432/auth"
    jwt_secret: str
    access_token_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
