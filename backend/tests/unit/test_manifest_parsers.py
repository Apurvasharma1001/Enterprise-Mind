from pathlib import Path
from xml.etree.ElementTree import ParseError

import pytest

from app.analysis.manifests.build_gradle import parse_build_gradle
from app.analysis.manifests.cargo_toml import parse_cargo_toml
from app.analysis.manifests.compose_file import parse_compose_file
from app.analysis.manifests.dockerfile import parse_dockerfile
from app.analysis.manifests.go_mod import parse_go_mod
from app.analysis.manifests.package_json import parse_package_json
from app.analysis.manifests.pom_xml import parse_pom_xml
from app.analysis.manifests.pyproject_toml import parse_pyproject_toml
from app.analysis.manifests.requirements_txt import parse_requirements_txt

# The fixture names end in .fixture so that GitHub's dependency graph does not take them for
# manifests of this repository and warn about the versions they name.
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "manifests"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_requirements_file_skips_comments_options_paths_and_addresses() -> None:
    assert parse_requirements_txt(read_fixture("requirements.txt.fixture")) == [
        ("fastapi", ">=0.115,<1.0"),
        ("sqlalchemy", "==2.0.36"),
        ("psycopg2-binary", "==2.9.10"),
        ("pywin32", ">=306"),
        ("requests", ">=2.32"),
        ("python-dotenv", None),
    ]


def test_pyproject_reads_project_optional_and_group_dependencies() -> None:
    assert parse_pyproject_toml(read_fixture("pyproject.toml.fixture")) == [
        ("fastapi", ">=0.115"),
        ("uvicorn", ">=0.32"),
        ("pydantic-settings", ">=2.6"),
        ("asyncpg", ">=0.30"),
        ("pytest", ">=8.3"),
        ("ruff", ">=0.8"),
        ("coverage", ">=7.6"),
    ]


def test_poetry_pyproject_reads_dependency_tables_but_not_the_python_version() -> None:
    assert parse_pyproject_toml(read_fixture("poetry-pyproject.toml.fixture")) == [
        ("django", "^5.1"),
        ("celery", "^5.4"),
        ("internal-tools", None),
        ("pytest", "^8.3"),
    ]


def test_package_json_reads_every_dependency_field() -> None:
    assert parse_package_json(read_fixture("package.json.fixture")) == [
        ("next", "15.0.3"),
        ("react", "^18.3.1"),
        ("pg", "^8.13.1"),
        ("typescript", "^5.6.3"),
        ("eslint", "^9.15.0"),
        ("react-dom", ">=18"),
    ]


def test_pom_reads_the_parent_and_dependencies_as_group_and_artifact() -> None:
    assert parse_pom_xml(read_fixture("pom.xml.fixture")) == [
        ("org.springframework.boot:spring-boot-starter-parent", "3.4.0"),
        ("org.springframework.boot:spring-boot-starter-web", None),
        ("org.postgresql:postgresql", None),
        ("org.testcontainers:testcontainers-bom", "${testcontainers.version}"),
    ]


def test_pom_with_nested_entities_is_refused() -> None:
    with pytest.raises(ParseError, match="amplification"):
        parse_pom_xml(read_fixture("billion-laughs-pom.xml.fixture"))


@pytest.mark.parametrize("name", ["build.gradle.fixture", "build.gradle.kts.fixture"])
def test_gradle_scripts_in_groovy_and_kotlin_give_the_same_dependencies(name: str) -> None:
    assert parse_build_gradle(read_fixture(name)) == [
        ("org.springframework.boot:spring-boot-starter-web", None),
        ("com.google.guava:guava", "33.3.1-jre"),
        ("org.postgresql:postgresql", "42.7.4"),
        ("org.junit.jupiter:junit-jupiter", "5.11.3"),
    ]


def test_go_mod_leaves_out_indirect_requirements() -> None:
    assert parse_go_mod(read_fixture("go.mod.fixture")) == [
        ("github.com/gin-gonic/gin", "v1.10.0"),
        ("github.com/jackc/pgx/v5", "v5.7.1"),
        ("github.com/stretchr/testify", "v1.10.0"),
    ]


def test_cargo_manifest_reads_versions_from_strings_and_tables() -> None:
    assert parse_cargo_toml(read_fixture("Cargo.toml.fixture")) == [
        ("axum", "0.7.9"),
        ("serde", "1.0.215"),
        ("tokio-postgres", "0.7.12"),
        ("ledger-core", None),
        ("proptest", "1.5.0"),
    ]


def test_dockerfile_leaves_out_scratch_earlier_stages_and_variables() -> None:
    assert parse_dockerfile(read_fixture("Dockerfile.fixture")) == [
        ("node", "22-alpine"),
        ("ghcr.io/astral-sh/uv", "0.5.4"),
    ]


def test_compose_file_reads_pulled_images_but_not_built_ones() -> None:
    assert parse_compose_file(read_fixture("docker-compose.yml.fixture")) == [
        ("postgres", "17"),
        ("redis", "7.4-alpine"),
        ("localhost:5000/payments", "1.4"),
        ("registry.example.com:5000/ledger", None),
        ("traefik", None),
    ]
