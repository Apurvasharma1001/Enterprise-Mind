"""The dependencies a manifest declares, and the shape of a manifest parser (FR-12)."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class Ecosystem(StrEnum):
    """The package registry a dependency's name belongs to, with Docker images as one more."""

    PYPI = "pypi"
    NPM = "npm"
    MAVEN = "maven"
    GO = "go"
    CARGO = "cargo"
    DOCKER = "docker"


@dataclass(frozen=True)
class Dependency:
    name: str
    # The version or range as the manifest writes it, such as "==2.31.0", "^18.2.0" or "16".
    version: str | None
    ecosystem: Ecosystem
    evidence_path: str


# A parser turns a manifest's text into the name and written version of each dependency.
NameAndVersion = tuple[str, str | None]
ManifestParser = Callable[[str], list[NameAndVersion]]
