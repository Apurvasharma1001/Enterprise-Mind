import pytest

from app.analysis.languages import detect_language


@pytest.mark.parametrize(
    ("path", "language"),
    [
        ("app/main.py", "Python"),
        ("web/components/ProjectCard.TSX", "TypeScript"),
        ("docs/guide.md", "Markdown"),
        ("Makefile", "Makefile"),
        ("Dockerfile", "Dockerfile"),
        ("deploy/Dockerfile.prod", "Dockerfile"),
        ("deploy/worker.dockerfile", "Dockerfile"),
    ],
)
def test_language_comes_from_the_file_name_or_extension(path: str, language: str) -> None:
    assert detect_language(path) == language


@pytest.mark.parametrize("path", ["LICENSE", ".gitignore", "data/sales.csv", "logo.png"])
def test_files_of_no_known_language_get_none(path: str) -> None:
    assert detect_language(path) is None
