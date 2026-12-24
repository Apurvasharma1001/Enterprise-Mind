from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.completion_signals import ChecklistItem
from app.analysis.contributors import Contributor, FileModification
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.file_inventory import InventoryFile
from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import DetectedTechnology, TechnologySource
from app.db.models import (
    ContributorFile,
    Dataset,
    Issue,
    Milestone,
    ReadmeChecklistItem,
    Release,
    Repository,
    RepositoryContributor,
    RepositoryDataset,
    RepositoryFile,
    RepositoryTechnology,
    Technology,
)
from app.github.repository_facts import GitHubIssue, GitHubMilestone, GitHubRelease
from app.knowledge.postgres_writer import (
    replace_checklist_items,
    replace_contributors,
    replace_datasets,
    replace_files,
    replace_issues,
    replace_milestones,
    replace_releases,
    replace_technologies,
)

pytestmark = pytest.mark.anyio

CHANGED_AT = datetime(2026, 12, 1, tzinfo=UTC)
PYTHON = DetectedTechnology(
    "Python", TechnologyCategory.LANGUAGE, None, TechnologySource.LANGUAGES_API, None
)
FASTAPI = DetectedTechnology(
    "FastAPI",
    TechnologyCategory.FRAMEWORK,
    "0.115.0",
    TechnologySource.MANIFEST,
    "requirements.txt",
)
MNIST = DetectedDataset(
    "MNIST", DatasetKind.LIBRARY, "train.py", 12, DetectionRule.TORCHVISION_DATASET
)
ISSUE = GitHubIssue(1, False, "Refund a payment", "open", CHANGED_AT, None, "Version 1")
RELEASE = GitHubRelease("v0.1.0", CHANGED_AT)
MILESTONE = GitHubMilestone("Version 1", "open", 1, 0, None)
CHECKLIST_ITEM = ChecklistItem("README.md", 7, "Refund a payment", is_done=False)
REPOSITORY_COLUMNS = {
    "repo_files": RepositoryFile.repository_id,
    "repo_technologies": RepositoryTechnology.repository_id,
    "repo_datasets": RepositoryDataset.repository_id,
    "contributors": RepositoryContributor.repository_id,
    "issues": Issue.repository_id,
    "releases": Release.repository_id,
    "milestones": Milestone.repository_id,
    "readme_checklist_items": ReadmeChecklistItem.repository_id,
}


@pytest.fixture
async def repositories(session: AsyncSession) -> list[Repository]:
    """Two repositories to store facts for."""
    repositories = [
        Repository(
            github_id=github_id,
            owner="technova",
            name=name,
            url=f"https://github.com/technova/{name}",
            default_branch="main",
            is_archived=False,
            stars=0,
            size_kb=100,
        )
        for github_id, name in ((1, "payment-service"), (2, "inventory-api"))
    ]
    session.add_all(repositories)
    await session.flush()
    return repositories


def author_of(*paths: str) -> Contributor:
    """An author whose commits changed the given files."""
    modified_files = [FileModification(path, 2, CHANGED_AT) for path in paths]
    return Contributor(
        "Asha Rao", "asha@example.test", None, 3, CHANGED_AT, CHANGED_AT, modified_files
    )


async def store_facts(session: AsyncSession, repository_id: int, *paths: str) -> None:
    """Store a repository's facts as a sync does, with the given files in its inventory."""
    files = [InventoryFile(path, "Python", 120, "4f2a9c1", "asha@example.test") for path in paths]
    await replace_files(session, repository_id, files)
    await replace_technologies(session, repository_id, [PYTHON, FASTAPI])
    await replace_datasets(session, repository_id, [MNIST])
    await replace_contributors(session, repository_id, [author_of(*paths)])
    await replace_issues(session, repository_id, [ISSUE])
    await replace_releases(session, repository_id, [RELEASE])
    await replace_milestones(session, repository_id, [MILESTONE])
    await replace_checklist_items(session, repository_id, [CHECKLIST_ITEM])


async def remove_facts(session: AsyncSession, repository_id: int) -> None:
    """Store no facts of any kind, as for a repository emptied on GitHub."""
    await replace_files(session, repository_id, [])
    await replace_technologies(session, repository_id, [])
    await replace_datasets(session, repository_id, [])
    await replace_contributors(session, repository_id, [])
    await replace_issues(session, repository_id, [])
    await replace_releases(session, repository_id, [])
    await replace_milestones(session, repository_id, [])
    await replace_checklist_items(session, repository_id, [])


async def count_facts(session: AsyncSession, repository_id: int) -> dict[str, int]:
    """Count the repository's rows in each table of facts."""
    counts: dict[str, int] = {}
    for table, repository_column in REPOSITORY_COLUMNS.items():
        statement = select(func.count()).where(repository_column == repository_id)
        counts[table] = (await session.execute(statement)).scalar_one()
    contributor_files = (
        select(func.count())
        .select_from(ContributorFile)
        .join(RepositoryContributor)
        .where(RepositoryContributor.repository_id == repository_id)
    )
    counts["contributor_files"] = (await session.execute(contributor_files)).scalar_one()
    return counts


async def test_storing_the_same_facts_twice_keeps_one_copy(
    session: AsyncSession, repositories: list[Repository]
) -> None:
    repository_id = repositories[0].id

    await store_facts(session, repository_id, "app.py", "README.md")
    await store_facts(session, repository_id, "app.py", "README.md")

    assert await count_facts(session, repository_id) == {
        "repo_files": 2,
        "repo_technologies": 2,
        "repo_datasets": 1,
        "contributors": 1,
        "issues": 1,
        "releases": 1,
        "milestones": 1,
        "readme_checklist_items": 1,
        "contributor_files": 2,
    }


async def test_file_missing_at_the_next_sync_is_removed_with_its_contributor_rows(
    session: AsyncSession, repositories: list[Repository]
) -> None:
    repository_id = repositories[0].id

    await store_facts(session, repository_id, "app.py", "old_report.py")
    await store_facts(session, repository_id, "app.py")

    assert list(await session.scalars(select(RepositoryFile.path))) == ["app.py"]
    assert list(await session.scalars(select(ContributorFile.path))) == ["app.py"]


async def test_repositories_that_use_one_technology_or_dataset_share_its_row(
    session: AsyncSession, repositories: list[Repository]
) -> None:
    for repository in repositories:
        await replace_technologies(session, repository.id, [FASTAPI])
        await replace_datasets(session, repository.id, [MNIST])

    assert list(await session.scalars(select(Technology.name))) == ["FastAPI"]
    assert list(await session.scalars(select(Dataset.name))) == ["MNIST"]
    users = select(RepositoryTechnology.repository_id).order_by(RepositoryTechnology.repository_id)
    assert list(await session.scalars(users)) == [repository.id for repository in repositories]


async def test_storing_one_repositorys_facts_leaves_the_other_repositorys_facts_alone(
    session: AsyncSession, repositories: list[Repository]
) -> None:
    first, second = repositories
    await store_facts(session, first.id, "app.py")
    await store_facts(session, second.id, "main.py")
    second_counts = await count_facts(session, second.id)

    await remove_facts(session, first.id)

    assert set((await count_facts(session, first.id)).values()) == {0}
    assert await count_facts(session, second.id) == second_counts


async def test_technology_keeps_its_version_source_and_evidence_file(
    session: AsyncSession, repositories: list[Repository]
) -> None:
    await replace_technologies(session, repositories[0].id, [PYTHON, FASTAPI])

    stored = await session.execute(
        select(
            Technology.name,
            RepositoryTechnology.version,
            RepositoryTechnology.source,
            RepositoryTechnology.evidence_path,
        )
        .select_from(RepositoryTechnology)
        .join(Technology)
        .order_by(Technology.name)
    )
    assert stored.all() == [
        ("FastAPI", "0.115.0", TechnologySource.MANIFEST, "requirements.txt"),
        ("Python", None, TechnologySource.LANGUAGES_API, None),
    ]


async def test_issue_listed_on_two_overlapping_pages_is_stored_once(
    session: AsyncSession, repositories: list[Repository]
) -> None:
    repository_id = repositories[0].id

    await replace_issues(session, repository_id, [ISSUE, ISSUE])

    assert (await count_facts(session, repository_id))["issues"] == 1
