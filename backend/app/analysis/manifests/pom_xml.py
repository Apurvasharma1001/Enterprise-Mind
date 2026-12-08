"""Read the parent and the dependencies of a Maven pom.xml (FR-12)."""

from xml.etree import ElementTree

from app.analysis.manifests.dependency import NameAndVersion

# "{*}" matches a tag in any XML namespace; most POMs put every tag in the Maven namespace. The
# parent counts too: many projects name their framework only there, as with Spring Boot.
DEPENDENCY_PATHS = (
    "{*}parent",
    "{*}dependencies/{*}dependency",
    "{*}dependencyManagement/{*}dependencies/{*}dependency",
)


def parse_pom_xml(text: str) -> list[NameAndVersion]:
    """Read each dependency as "groupId:artifactId" with its version as written."""
    # ElementTree raises an error at an external entity instead of loading it, and expat 2.4.1
    # and later stop the nested entity expansion of a "billion laughs" file.
    project = ElementTree.fromstring(text)
    dependencies = []
    for path in DEPENDENCY_PATHS:
        for element in project.iterfind(path):
            group_id = element.findtext("{*}groupId", "").strip()
            artifact_id = element.findtext("{*}artifactId", "").strip()
            # A version such as ${spring.version} names a property; it is kept as written.
            version = element.findtext("{*}version", "").strip() or None
            if group_id and artifact_id:
                dependencies.append((f"{group_id}:{artifact_id}", version))
    return dependencies
