"""Find the manifests among a repository's files and read their dependencies (FR-12)."""

import json
import logging
import tomllib
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from xml.etree.ElementTree import ParseError

from app.analysis.manifests.build_gradle import parse_build_gradle
from app.analysis.manifests.cargo_toml import parse_cargo_toml
from app.analysis.manifests.compose_file import parse_compose_file
from app.analysis.manifests.dependency import Dependency, Ecosystem, ManifestParser
from app.analysis.manifests.dockerfile import parse_dockerfile
from app.analysis.manifests.go_mod import parse_go_mod
from app.analysis.manifests.package_json import parse_package_json
from app.analysis.manifests.pom_xml import parse_pom_xml
from app.analysis.manifests.pyproject_toml import parse_pyproject_toml
from app.analysis.manifests.requirements_txt import parse_requirements_txt

logger = logging.getLogger(__name__)

# File name patterns, as fnmatch reads them, with the ecosystem and the parser of each.
MANIFEST_TYPES: dict[str, tuple[Ecosystem, ManifestParser]] = {
    "requirements*.txt": (Ecosystem.PYPI, parse_requirements_txt),
    "pyproject.toml": (Ecosystem.PYPI, parse_pyproject_toml),
    "package.json": (Ecosystem.NPM, parse_package_json),
    "pom.xml": (Ecosystem.MAVEN, parse_pom_xml),
    "build.gradle": (Ecosystem.MAVEN, parse_build_gradle),
    "build.gradle.kts": (Ecosystem.MAVEN, parse_build_gradle),
    "go.mod": (Ecosystem.GO, parse_go_mod),
    "Cargo.toml": (Ecosystem.CARGO, parse_cargo_toml),
    "Dockerfile": (Ecosystem.DOCKER, parse_dockerfile),
    "Dockerfile.*": (Ecosystem.DOCKER, parse_dockerfile),
    "*.dockerfile": (Ecosystem.DOCKER, parse_dockerfile),
    "docker-compose*.yml": (Ecosystem.DOCKER, parse_compose_file),
    "docker-compose*.yaml": (Ecosystem.DOCKER, parse_compose_file),
    "compose*.yml": (Ecosystem.DOCKER, parse_compose_file),
    "compose*.yaml": (Ecosystem.DOCKER, parse_compose_file),
}
# A manifest that is not valid UTF-8, JSON, TOML or XML is skipped. The JSON and TOML readers
# work recursively, so a file nested thousands of levels deep raises RecursionError.
MANIFEST_ERRORS = (
    UnicodeDecodeError,
    json.JSONDecodeError,
    tomllib.TOMLDecodeError,
    ParseError,
    RecursionError,
)


def read_manifests(clone_path: Path, paths: list[str]) -> list[Dependency]:
    """Read the dependencies of each manifest among the paths, skipping broken manifests."""
    dependencies = []
    for path in paths:
        manifest_type = find_manifest_type(path)
        if manifest_type is None:
            continue
        ecosystem, parser = manifest_type
        try:
            # utf-8-sig also reads a file that starts with the byte order mark some editors add.
            declared = parser((clone_path / path).read_text(encoding="utf-8-sig"))
        except MANIFEST_ERRORS as error:
            logger.warning("skipped manifest %s: %s", path, error)
            continue
        dependencies += [Dependency(name, version, ecosystem, path) for name, version in declared]
    return dependencies


def find_manifest_type(path: str) -> tuple[Ecosystem, ManifestParser] | None:
    """Return the ecosystem and the parser for a manifest's file name, or None for other files."""
    file_name = PurePosixPath(path).name
    for pattern, manifest_type in MANIFEST_TYPES.items():
        if fnmatchcase(file_name, pattern):
            return manifest_type
    return None
