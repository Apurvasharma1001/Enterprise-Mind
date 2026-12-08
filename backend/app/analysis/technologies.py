"""Turn manifest dependencies and GitHub's languages into technologies with evidence (FR-12)."""

import re
from dataclasses import dataclass
from enum import StrEnum

from app.analysis.known_technologies import (
    DATABASE_OF_DRIVER,
    KNOWN_TECHNOLOGIES,
    TechnologyCategory,
)
from app.analysis.manifests.dependency import Dependency, Ecosystem


class TechnologySource(StrEnum):
    MANIFEST = "manifest"
    LANGUAGES_API = "languages_api"


@dataclass(frozen=True)
class DetectedTechnology:
    name: str
    category: TechnologyCategory
    version: str | None
    source: TechnologySource
    # The manifest that names the technology; GitHub's language statistics name no file.
    evidence_path: str | None


def detect_technologies(
    dependencies: list[Dependency], languages: list[str]
) -> list[DetectedTechnology]:
    """List the languages GitHub reports, then the technologies the manifests name."""
    technologies = [
        DetectedTechnology(
            language, TechnologyCategory.LANGUAGE, None, TechnologySource.LANGUAGES_API, None
        )
        for language in languages
    ]
    for dependency in dependencies:
        technologies += describe_dependency(dependency)
    # A manifest can name one technology twice, such as two PostgreSQL drivers, or one package
    # in both dependencies and devDependencies; the first mention in each file is kept.
    first_mentions: dict[tuple[str, str | None], DetectedTechnology] = {}
    for technology in technologies:
        first_mentions.setdefault((technology.name, technology.evidence_path), technology)
    return list(first_mentions.values())


def describe_dependency(dependency: Dependency) -> list[DetectedTechnology]:
    """Name the technology a dependency stands for, and the database a driver implies."""
    known = find_in_table(KNOWN_TECHNOLOGIES, dependency)
    if known is not None:
        name, category = known
    elif dependency.ecosystem is Ecosystem.DOCKER:
        # An image runs beside the code as a service, such as a proxy, so it counts as a tool.
        name, category = dependency.name, TechnologyCategory.TOOL
    else:
        name, category = dependency.name, TechnologyCategory.LIBRARY
    source, path = TechnologySource.MANIFEST, dependency.evidence_path
    technologies = [DetectedTechnology(name, category, dependency.version, source, path)]
    database = find_in_table(DATABASE_OF_DRIVER, dependency)
    if database is not None:
        # The driver's version says nothing about the database's version.
        technologies.append(
            DetectedTechnology(database, TechnologyCategory.DATABASE, None, source, path)
        )
    return technologies


def find_in_table[T](table: dict[tuple[Ecosystem, str], T], dependency: Dependency) -> T | None:
    """Look a dependency up under each of its lookup names, most specific first."""
    for name in list_lookup_names(dependency):
        value = table.get((dependency.ecosystem, name))
        if value is not None:
            return value
    return None


def list_lookup_names(dependency: Dependency) -> list[str]:
    """Return the names under which the tables in known_technologies may list a dependency."""
    match dependency.ecosystem:
        case Ecosystem.MAVEN:
            # Spring Boot alone has dozens of artifacts, so a group can stand for all of them.
            return [dependency.name, dependency.name.split(":", 1)[0]]
        case Ecosystem.GO:
            # From version 2 on, a Go module path ends in its major version, as in ".../pgx/v5".
            return [re.sub(r"/v\d+$", "", dependency.name)]
        case Ecosystem.DOCKER:
            # "bitnami/postgresql" and "docker.io/library/postgres" are known by their last part.
            return [dependency.name.rsplit("/", 1)[-1]]
        case _:
            return [dependency.name]
