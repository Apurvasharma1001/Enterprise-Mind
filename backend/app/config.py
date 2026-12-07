from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Docker Compose reads the same file, so it sits at the repository root.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr

    neo4j_uri: str
    neo4j_password: SecretStr

    qdrant_url: str
    redis_url: str
    kafka_bootstrap_servers: str
