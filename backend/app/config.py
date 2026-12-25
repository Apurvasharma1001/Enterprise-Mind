from functools import cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Docker Compose reads the same file, so it sits at the repository root.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# RFC 7518 (section 3.2) asks for an HS256 key at least as long as the hash it feeds: 32 bytes.
JWT_SECRET_KEY_MIN_LENGTH = 32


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
    model_service_url: str
    # Where this code reaches Ollama, and the model there that plans and writes the answers (D-59).
    ollama_base_url: str
    ollama_model: str
    # The workers keep a clone of each repository here: outside this project's own repository,
    # and on the WSL2 disk, where git is fast (D-42).
    clones_path: Path

    jwt_secret_key: SecretStr
    # Only scripts/set_demo_passwords.py reads this, so the API starts without it.
    demo_user_password: SecretStr | None = None
    # Only the GitHub client reads this, so the API starts without it.
    github_token: SecretStr | None = None
    # A write token for the demo organization that only the demo scripts read (D-39); the app
    # itself never writes to GitHub.
    demo_github_token: SecretStr | None = None

    @field_validator("jwt_secret_key")
    @classmethod
    def check_jwt_secret_key_length(cls, jwt_secret_key: SecretStr) -> SecretStr:
        if len(jwt_secret_key.get_secret_value()) < JWT_SECRET_KEY_MIN_LENGTH:
            raise ValueError(f"must be at least {JWT_SECRET_KEY_MIN_LENGTH} characters long")
        return jwt_secret_key

    @field_validator("clones_path")
    @classmethod
    def expand_home_folder(cls, clones_path: Path) -> Path:
        # A shell turns "~" into the home folder, but .env is not read by a shell.
        return clones_path.expanduser()


@cache
def get_settings() -> Settings:
    # Read .env once; every request then reuses the same settings.
    return Settings()
