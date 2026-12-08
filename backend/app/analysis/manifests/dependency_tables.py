"""Read dependency lists and tables from manifests that json or tomllib has decoded.

Manifests are written by hand, so each value's type is checked before it is used.
"""

from typing import Any

from app.analysis.manifests.dependency import NameAndVersion


def find_table(document: Any, *keys: str) -> dict[str, Any]:
    """Follow keys through nested tables; a missing key or a value of another type gives {}."""
    table = document
    for key in keys:
        table = table.get(key) if isinstance(table, dict) else None
    return table if isinstance(table, dict) else {}


def read_strings(value: Any) -> list[str]:
    """Return the strings in a list, or an empty list when the value is not a list."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def read_dependency_table(table: dict[str, Any]) -> list[NameAndVersion]:
    """Read a table of names and versions, where a version may sit in a table of its own."""
    # Cargo and Poetry write serde = "1.0" or serde = { version = "1.0", features = [...] }; a
    # dependency taken from a path or a git address has no version.
    dependencies = []
    for name, value in table.items():
        version = value.get("version") if isinstance(value, dict) else value
        dependencies.append((name, version if isinstance(version, str) else None))
    return dependencies
