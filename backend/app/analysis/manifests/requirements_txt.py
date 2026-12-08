"""Read pip requirements files, such as requirements.txt and requirements-dev.txt (FR-12)."""

import re

from app.analysis.manifests.dependency import NameAndVersion

# A PEP 508 requirement such as "uvicorn[standard]>=0.32; python_version > '3.8'": a name,
# optional extras in brackets, then version specifiers up to an environment marker after ";".
# A name starts with a letter or digit, so comments, options such as -r and paths such as
# ./package never match.
REQUIREMENT_PATTERN = re.compile(
    r"(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(?P<version>[^;]*)"
)
# What may follow a name: a comparison such as ">=", a version range in brackets as in
# "requests (>=2.0)", or "@" and an address to install from.
VERSION_STARTS = ("<", ">", "=", "!", "~", "(", "@")
# pip ends a requirement at " #" (a comment), at " -" (an option such as --hash) and at a final
# "\" (the requirement goes on in the next line).
LINE_END_PATTERN = re.compile(r"\s+[#-].*|\s*\\$")


def parse_requirements_txt(text: str) -> list[NameAndVersion]:
    """Read a pip requirements file; comments, options, paths and addresses are skipped."""
    return parse_requirement_list([LINE_END_PATTERN.sub("", line) for line in text.splitlines()])


def parse_requirement_list(requirements: list[str]) -> list[NameAndVersion]:
    """Parse each PEP 508 requirement, leaving out the strings that are not requirements."""
    parsed = [parse_requirement(requirement) for requirement in requirements]
    return [dependency for dependency in parsed if dependency is not None]


def parse_requirement(requirement: str) -> NameAndVersion | None:
    """Split a PEP 508 requirement into its normalized name and its version specifiers."""
    match = REQUIREMENT_PATTERN.match(requirement.strip())
    if match is None:
        return None
    version = match["version"].strip()
    if version and not version.startswith(VERSION_STARTS):
        # An address such as "git+https://..." matches as a name followed by other text.
        return None
    if version.startswith("@"):
        # "name @ https://..." installs from an address and names no version.
        version = ""
    return normalize_package_name(match["name"]), version.strip("()").strip() or None


def normalize_package_name(name: str) -> str:
    """Write a Python package name as PEP 503 does, so "Flask_Login" and "flask-login" match."""
    return re.sub(r"[-_.]+", "-", name).lower()
