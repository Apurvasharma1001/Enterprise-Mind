"""Read the crates a Rust Cargo.toml depends on (FR-12)."""

import tomllib

from app.analysis.manifests.dependency import NameAndVersion
from app.analysis.manifests.dependency_tables import find_table, read_dependency_table

DEPENDENCY_TABLES = (
    ("dependencies",),
    ("dev-dependencies",),
    ("build-dependencies",),
    # The root manifest of a workspace lists versions that its member crates share.
    ("workspace", "dependencies"),
)


def parse_cargo_toml(text: str) -> list[NameAndVersion]:
    """Read the dependency tables of a crate or a workspace, with each version as written."""
    document = tomllib.loads(text)
    return [
        dependency
        for keys in DEPENDENCY_TABLES
        for dependency in read_dependency_table(find_table(document, *keys))
    ]
