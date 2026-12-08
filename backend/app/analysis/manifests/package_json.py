"""Read the dependencies of an npm package.json (FR-12)."""

import json

from app.analysis.manifests.dependency import NameAndVersion
from app.analysis.manifests.dependency_tables import find_table, read_dependency_table

DEPENDENCY_FIELDS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")


def parse_package_json(text: str) -> list[NameAndVersion]:
    """Read every dependency field of package.json, with each version range as written."""
    document = json.loads(text)
    return [
        dependency
        for field in DEPENDENCY_FIELDS
        for dependency in read_dependency_table(find_table(document, field))
    ]
