from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"

# Docker Compose passes these to other services; the backend does not read them.
COMPOSE_ONLY_VARIABLES = {"MODEL_DEVICE"}


def read_variable_names(env_file: Path) -> set[str]:
    lines = env_file.read_text().splitlines()
    return {line.split("=", 1)[0] for line in lines if line and not line.startswith("#")}


def test_env_example_lists_every_setting() -> None:
    setting_names = {name.upper() for name in Settings.model_fields}

    assert read_variable_names(ENV_EXAMPLE) == setting_names | COMPOSE_ONLY_VARIABLES


def test_short_jwt_secret_key_is_rejected() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(jwt_secret_key="change-me")
