"""Read the images the services of a Docker Compose file pull (FR-12)."""

import re

from app.analysis.manifests.dependency import NameAndVersion
from app.analysis.manifests.dockerfile import split_image_reference

# Compose files are YAML, which the standard library cannot read. The keys needed here, image:
# and build:, sit on lines of their own in practice, so the file is read line by line.
IMAGE_PATTERN = re.compile(r"""image:\s*["']?(?P<image>[^"'\s#]+)""")


def parse_compose_file(text: str) -> list[NameAndVersion]:
    """Read each image a service pulls, leaving out images named by variables such as ${TAG}."""
    lines = text.splitlines()
    images = []
    for index, line in enumerate(lines):
        match = IMAGE_PATTERN.match(line.strip())
        if match is None or "$" in match["image"]:
            continue
        # Beside build:, image: names the image Compose builds from the repository's own code.
        if not has_sibling_key(lines, index, "build:"):
            images.append(split_image_reference(match["image"]))
    return images


def has_sibling_key(lines: list[str], index: int, key: str) -> bool:
    """Tell whether the YAML mapping that holds lines[index] also holds the given key."""
    # The keys of one mapping share an indentation, and a line indented less ends the mapping.
    indent = count_indent(lines[index])
    for step in (-1, 1):
        position = index + step
        while 0 <= position < len(lines) and is_inside_mapping(lines[position], indent):
            line = lines[position]
            if count_indent(line) == indent and line.strip().startswith(key):
                return True
            position += step
    return False


def is_inside_mapping(line: str, indent: int) -> bool:
    """Tell whether a line can belong to a mapping at this indentation."""
    # Blank lines and comments never end a mapping, whatever their indentation.
    stripped = line.strip()
    return not stripped or stripped.startswith("#") or count_indent(line) >= indent


def count_indent(line: str) -> int:
    """Count the spaces at the start of a line; YAML does not allow tabs there."""
    return len(line) - len(line.lstrip(" "))
