from app.analysis.known_technologies import TechnologyCategory
from app.analysis.manifests.dependency import Dependency, Ecosystem
from app.analysis.technologies import DetectedTechnology, TechnologySource, detect_technologies


def from_manifest(
    name: str, category: TechnologyCategory, version: str | None, path: str
) -> DetectedTechnology:
    return DetectedTechnology(name, category, version, TechnologySource.MANIFEST, path)


def test_known_framework_gets_its_name_category_and_written_version() -> None:
    fastapi = Dependency("fastapi", ">=0.115", Ecosystem.PYPI, "pyproject.toml")

    assert detect_technologies([fastapi], []) == [
        from_manifest("FastAPI", TechnologyCategory.FRAMEWORK, ">=0.115", "pyproject.toml"),
    ]


def test_unknown_package_is_a_library_under_its_own_name() -> None:
    lodash = Dependency("lodash", "^4.17.21", Ecosystem.NPM, "web/package.json")

    assert detect_technologies([lodash], []) == [
        from_manifest("lodash", TechnologyCategory.LIBRARY, "^4.17.21", "web/package.json"),
    ]


def test_database_driver_gives_a_library_and_its_database() -> None:
    asyncpg = Dependency("asyncpg", ">=0.30", Ecosystem.PYPI, "requirements.txt")

    assert detect_technologies([asyncpg], []) == [
        from_manifest("asyncpg", TechnologyCategory.LIBRARY, ">=0.30", "requirements.txt"),
        from_manifest("PostgreSQL", TechnologyCategory.DATABASE, None, "requirements.txt"),
    ]


def test_maven_artifacts_are_known_by_their_group() -> None:
    starter_name = "org.springframework.boot:spring-boot-starter-web"
    starter = Dependency(starter_name, None, Ecosystem.MAVEN, "pom.xml")

    assert detect_technologies([starter], []) == [
        from_manifest("Spring Boot", TechnologyCategory.FRAMEWORK, None, "pom.xml"),
    ]


def test_go_modules_are_known_without_their_major_version() -> None:
    pgx = Dependency("github.com/jackc/pgx/v5", "v5.7.1", Ecosystem.GO, "go.mod")

    assert detect_technologies([pgx], []) == [
        from_manifest("github.com/jackc/pgx/v5", TechnologyCategory.LIBRARY, "v5.7.1", "go.mod"),
        from_manifest("PostgreSQL", TechnologyCategory.DATABASE, None, "go.mod"),
    ]


def test_image_tag_is_the_version_and_an_unknown_image_is_a_tool() -> None:
    postgres = Dependency("docker.io/library/postgres", "17", Ecosystem.DOCKER, "compose.yml")
    traefik = Dependency("traefik", "3.2", Ecosystem.DOCKER, "compose.yml")

    assert detect_technologies([postgres, traefik], []) == [
        from_manifest("PostgreSQL", TechnologyCategory.DATABASE, "17", "compose.yml"),
        from_manifest("traefik", TechnologyCategory.TOOL, "3.2", "compose.yml"),
    ]


def test_languages_from_github_name_no_evidence_file() -> None:
    assert detect_technologies([], ["Python", "TypeScript"]) == [
        DetectedTechnology(
            "Python", TechnologyCategory.LANGUAGE, None, TechnologySource.LANGUAGES_API, None
        ),
        DetectedTechnology(
            "TypeScript", TechnologyCategory.LANGUAGE, None, TechnologySource.LANGUAGES_API, None
        ),
    ]


def test_technology_named_twice_in_one_file_is_kept_once() -> None:
    dependencies = [
        Dependency("psycopg", None, Ecosystem.PYPI, "requirements.txt"),
        Dependency("asyncpg", None, Ecosystem.PYPI, "requirements.txt"),
        Dependency("asyncpg", None, Ecosystem.PYPI, "worker/requirements.txt"),
    ]

    assert detect_technologies(dependencies, []) == [
        from_manifest("psycopg", TechnologyCategory.LIBRARY, None, "requirements.txt"),
        from_manifest("PostgreSQL", TechnologyCategory.DATABASE, None, "requirements.txt"),
        from_manifest("asyncpg", TechnologyCategory.LIBRARY, None, "requirements.txt"),
        from_manifest("asyncpg", TechnologyCategory.LIBRARY, None, "worker/requirements.txt"),
        from_manifest("PostgreSQL", TechnologyCategory.DATABASE, None, "worker/requirements.txt"),
    ]
