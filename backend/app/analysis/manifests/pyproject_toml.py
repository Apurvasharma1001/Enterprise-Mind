"""Read pyproject.toml: PEP 621 dependencies, PEP 735 groups and Poetry's tables (FR-12)."""

import tomllib
from typing import Any

from app.analysis.manifests.dependency import NameAndVersion
from app.analysis.manifests.dependency_tables import (
    find_table,
    read_dependency_table,
    read_strings,
)
from app.analysis.manifests.requirements_txt import normalize_package_name, parse_requirement_list


def parse_pyproject_toml(text: str) -> list[NameAndVersion]:
    """Read the requirement lists of [project] and [dependency-groups], then Poetry's tables."""
    document = tomllib.loads(text)
    requirements = read_strings(find_table(document, "project").get("dependencies"))
    for group in find_table(document, "project", "optional-dependencies").values():
        requirements += read_strings(group)
    # A dependency group can include another group with a table; only its strings are read.
    for group in find_table(document, "dependency-groups").values():
        requirements += read_strings(group)
    return parse_requirement_list(requirements) + read_poetry_dependencies(document)


def read_poetry_dependencies(document: dict[str, Any]) -> list[NameAndVersion]:
    """Read Poetry's main, development and group dependency tables."""
    poetry = find_table(document, "tool", "poetry")
    tables = [find_table(poetry, "dependencies"), find_table(poetry, "dev-dependencies")]
    tables += [find_table(group, "dependencies") for group in find_table(poetry, "group").values()]
    return [
        (normalize_package_name(name), version)
        for table in tables
        for name, version in read_dependency_table(table)
        # Poetry lists the Python versions a project supports as a dependency named "python".
        if name != "python"
    ]
