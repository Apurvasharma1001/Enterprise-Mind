from pathlib import Path

import pytest

from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.repository_analysis import analyze_clone
from app.analysis.technologies import TechnologySource
from tests.git_repositories import commit_all, create_repository, write_file

pytestmark = pytest.mark.anyio

OCTOCAT = "Octo Cat <583231+octocat@users.noreply.github.com>"


@pytest.fixture
async def clone_path(tmp_path: Path) -> Path:
    """A checkout with a manifest, a data file, code that reads it and two authors."""
    repository_path = await create_repository(tmp_path / "clone")
    write_file(repository_path / "requirements.txt", "fastapi==0.115.0\n")
    write_file(repository_path / "data" / "sales.csv", "month,total\n")
    await commit_all(repository_path, "first commit")
    write_file(
        repository_path / "report.py", 'import pandas as pd\n\npd.read_csv("data/sales.csv")\n'
    )
    await commit_all(repository_path, "add the report", "--author", OCTOCAT)
    return repository_path


async def test_analysis_finds_the_files_technologies_datasets_and_contributors(
    clone_path: Path,
) -> None:
    analysis = await analyze_clone(clone_path, ["Python"])

    file_paths = sorted(file.path for file in analysis.files)
    assert file_paths == ["data/sales.csv", "report.py", "requirements.txt"]
    technologies = [
        (technology.name, technology.source, technology.evidence_path)
        for technology in analysis.technologies
    ]
    assert technologies == [
        ("Python", TechnologySource.LANGUAGES_API, None),
        ("FastAPI", TechnologySource.MANIFEST, "requirements.txt"),
    ]
    assert analysis.datasets == [
        DetectedDataset(
            "sales.csv", DatasetKind.LOCAL_FILE, "data/sales.csv", None, DetectionRule.DATA_FILE
        ),
        DetectedDataset(
            "sales.csv", DatasetKind.LOCAL_FILE, "report.py", 3, DetectionRule.PANDAS_READER
        ),
    ]
    contributors = [
        (
            contributor.git_email,
            contributor.github_login,
            [modification.path for modification in contributor.modified_files],
        )
        for contributor in analysis.contributors
    ]
    assert contributors == [
        ("583231+octocat@users.noreply.github.com", "octocat", ["report.py"]),
        ("author@example.com", None, ["data/sales.csv", "requirements.txt"]),
    ]


async def test_datasets_are_found_in_files_the_inventory_leaves_out(tmp_path: Path) -> None:
    repository_path = await create_repository(tmp_path / "clone")
    # A workbook is a binary file, which the inventory leaves out.
    (repository_path / "sales.xlsx").write_bytes(b"PK\x03\x04\x00\x00")
    await commit_all(repository_path, "add the workbook")

    analysis = await analyze_clone(repository_path, [])

    assert analysis.files == []
    assert [dataset.evidence_path for dataset in analysis.datasets] == ["sales.xlsx"]
