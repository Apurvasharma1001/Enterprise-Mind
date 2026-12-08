"""Read the dependencies of Gradle build scripts, build.gradle and build.gradle.kts (FR-12)."""

import re

from app.analysis.manifests.dependency import NameAndVersion

# A build script is a program, so it is searched with a pattern and never run. The pattern finds
# the usual form in Groovy and Kotlin: a configuration such as implementation, an optional "(",
# then a quoted "group:artifact" or "group:artifact:version".
DEPENDENCY_PATTERN = re.compile(
    r"""^\s*\w+\s*\(?\s*["']"""
    r"""(?P<group>[\w.-]+):(?P<artifact>[\w.-]+)(?::(?P<version>[^"':@]+))?""",
    re.MULTILINE,
)


def parse_build_gradle(text: str) -> list[NameAndVersion]:
    """Find dependencies written as "group:artifact:version" strings, as Maven names them."""
    return [
        (f"{match['group']}:{match['artifact']}", match["version"])
        for match in DEPENDENCY_PATTERN.finditer(text)
    ]
