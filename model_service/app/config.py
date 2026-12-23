from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # docker-compose.yml passes this on from .env.
    model_device: Literal["cuda", "cpu"]
