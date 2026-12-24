from pathlib import Path

import pytest

from app.analysis.completion_signals import ChecklistItem
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.repository_analysis import analyze_clone
from app.analysis.technologies import TechnologySource
from tests.git_repositories import commit_all, create_repository, write_file

pytestmark = pytest.mark.anyio

OCTOCAT = "Octo Cat <583231+octocat@users.noreply.github.com>"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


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


async def test_checklist_comes_from_the_main_readme_only(tmp_path: Path) -> None:
    repository_path = await create_repository(tmp_path / "clone")
    write_file(repository_path / "README.md", "# Sales reports\n\n- [x] Monthly report\n")
    write_file(repository_path / "examples" / "README.md", "- [ ] An example\n")
    await commit_all(repository_path, "describe the reports")

    analysis = await analyze_clone(repository_path, [])

    assert analysis.checklist_items == [
        ChecklistItem("README.md", 3, "Monthly report", is_done=True)
    ]


async def test_datasets_are_found_in_files_the_inventory_leaves_out(tmp_path: Path) -> None:
    repository_path = await create_repository(tmp_path / "clone")
    # A workbook is a binary file, which the inventory leaves out.
    (repository_path / "sales.xlsx").write_bytes(b"PK\x03\x04\x00\x00")
    await commit_all(repository_path, "add the workbook")

    analysis = await analyze_clone(repository_path, [])

    assert analysis.files == []
    assert [dataset.evidence_path for dataset in analysis.datasets] == ["sales.xlsx"]


async def test_tests_and_fixtures_are_inventoried_but_name_no_technologies_or_datasets(
    tmp_path: Path,
) -> None:
    repository_path = await create_repository(tmp_path / "clone")
    # The root and the tests hold the same Dockerfile and README; only the root's copies count.
    fixture_of_path = {
        "Dockerfile": "manifests/Dockerfile.fixture",
        "README.md": "datasets/README.md.fixture",
        "tests/fixtures/manifests/Dockerfile.fixture": "manifests/Dockerfile.fixture",
        "tests/fixtures/datasets/README.md.fixture": "datasets/README.md.fixture",
        "tests/test_training.py": "datasets/train_model.py.fixture",
    }
    for path, fixture_path in fixture_of_path.items():
        write_file(repository_path / path, (FIXTURES / fixture_path).read_text())
    await commit_all(repository_path, "add the code and its tests")

    analysis = await analyze_clone(repository_path, [])

    assert sorted(file.path for file in analysis.files) == sorted(fixture_of_path)
    assert {technology.evidence_path for technology in analysis.technologies} == {"Dockerfile"}
    assert {dataset.evidence_path for dataset in analysis.datasets} == {"README.md"}


async def test_files_marked_vendored_are_left_out_of_files_technologies_and_datasets(
    tmp_path: Path,
) -> None:
    repository_path = await create_repository(tmp_path / "clone")
    # Another project's code and data kept in this repository, as EnterpriseMind keeps its demo
    # repository stories (D-47).
    write_file(repository_path / ".gitattributes", "stories/** linguist-vendored\n")
    write_file(repository_path / "requirements.txt", "fastapi==0.115.0\n")
    write_file(repository_path / "stories" / "shop" / "requirements.txt", "pymongo==4.10.1\n")
    write_file(repository_path / "stories" / "shop" / "data" / "orders.csv", "id,total\n")
    await commit_all(repository_path, "add the service and a story")

    analysis = await analyze_clone(repository_path, [])

    assert sorted(file.path for file in analysis.files) == [".gitattributes", "requirements.txt"]
    assert [technology.name for technology in analysis.technologies] == ["FastAPI"]
    assert analysis.datasets == []
