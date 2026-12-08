"""Read the modules a Go go.mod file requires (FR-12)."""

import re

from app.analysis.manifests.dependency import NameAndVersion

# A module path, a version and maybe a comment: "github.com/jackc/pgx/v5 v5.7.1 // indirect". A
# comment line never matches, because a module path cannot start with "/".
REQUIREMENT_PATTERN = re.compile(
    r"(?P<module>[^\s/]\S*)\s+(?P<version>\S+)\s*(?://\s*(?P<comment>.*))?"
)
REQUIRE_BLOCK_START = re.compile(r"require\s*\(")


def parse_go_mod(text: str) -> list[NameAndVersion]:
    """Read the require lines and blocks, leaving out modules marked "// indirect"."""
    dependencies = []
    in_require_block = False
    for line in (raw_line.strip() for raw_line in text.splitlines()):
        if REQUIRE_BLOCK_START.fullmatch(line):
            in_require_block = True
            continue
        if line == ")":
            in_require_block = False
            continue
        if in_require_block:
            requirement = line
        elif line.startswith("require "):
            requirement = line.removeprefix("require ").strip()
        else:
            continue
        match = REQUIREMENT_PATTERN.fullmatch(requirement)
        # go mod tidy marks a module with "// indirect" when only other modules need it.
        if match and not (match["comment"] or "").startswith("indirect"):
            dependencies.append((match["module"], match["version"]))
    return dependencies
