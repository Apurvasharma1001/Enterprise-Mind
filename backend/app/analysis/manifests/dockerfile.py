"""Read the images a Dockerfile builds from (FR-12)."""

from app.analysis.manifests.dependency import NameAndVersion


def parse_dockerfile(text: str) -> list[NameAndVersion]:
    """Read each FROM image, leaving out scratch, earlier build stages and variables."""
    images = []
    stage_names: set[str] = set()
    for line in text.splitlines():
        # Flags such as --platform=linux/amd64 come before the image.
        words = [word for word in line.split() if not word.startswith("--")]
        if len(words) < 2 or words[0].upper() != "FROM":
            continue
        image = words[1]
        if image != "scratch" and "$" not in image and image.lower() not in stage_names:
            images.append(split_image_reference(image))
        if len(words) >= 4 and words[2].upper() == "AS":
            stage_names.add(words[3].lower())
    return images


def split_image_reference(image: str) -> NameAndVersion:
    """Split an image such as "ghcr.io/owner/app:1.2" into its name and its tag."""
    # A digest after "@" pins the exact image; the tag before it is the readable version.
    name_and_tag = image.split("@", 1)[0]
    name, separator, tag = name_and_tag.rpartition(":")
    # A ":" before the last "/" belongs to a registry's port, as in "localhost:5000/app".
    if not separator or "/" in tag:
        return name_and_tag, None
    return name, tag
