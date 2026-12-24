"""Store the facts the workers gather about a repository in PostgreSQL (SRS 6.1).

Each function replaces one kind of fact of one repository and leaves the commit to its caller,
so a worker stores the facts of its stage and the job's next status in one transaction (D-41).
"""

from dataclasses import asdict
from typing import Any

from sqlalchemy import delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.completion_signals import ChecklistItem
from app.analysis.contributors import Contributor
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind
from app.analysis.file_inventory import InventoryFile
from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import DetectedTechnology
from app.db.models import (
    Base,
    ContributorFile,
    Dataset,
    Issue,
    Milestone,
    ReadmeChecklistItem,
    Release,
    RepositoryContributor,
    RepositoryDataset,
    RepositoryFile,
    RepositoryTechnology,
    Technology,
)
from app.github.repository_facts import GitHubIssue, GitHubMilestone, GitHubRelease


async def replace_issues(
    session: AsyncSession, repository_id: int, issues: list[GitHubIssue]
) -> None:
    """Store the issues and pull requests GitHub lists now in place of the stored ones."""
    await session.execute(delete(Issue).where(Issue.repository_id == repository_id))
    rows = [asdict(issue) for issue in issues]
    await insert_listed_items(session, Issue, repository_id, rows)


async def replace_releases(
    session: AsyncSession, repository_id: int, releases: list[GitHubRelease]
) -> None:
    """Store the releases GitHub lists now in place of the stored ones."""
    await session.execute(delete(Release).where(Release.repository_id == repository_id))
    rows = [asdict(release) for release in releases]
    await insert_listed_items(session, Release, repository_id, rows)


async def replace_milestones(
    session: AsyncSession, repository_id: int, milestones: list[GitHubMilestone]
) -> None:
    """Store the milestones GitHub lists now in place of the stored ones."""
    await session.execute(delete(Milestone).where(Milestone.repository_id == repository_id))
    rows = [asdict(milestone) for milestone in milestones]
    await insert_listed_items(session, Milestone, repository_id, rows)


async def replace_files(
    session: AsyncSession, repository_id: int, files: list[InventoryFile]
) -> None:
    """Store the file inventory in place of the stored one, so deleted files disappear."""
    await session.execute(
        delete(RepositoryFile).where(RepositoryFile.repository_id == repository_id)
    )
    rows = [asdict(file) | {"repository_id": repository_id} for file in files]
    await insert_rows(session, RepositoryFile, rows)


async def replace_checklist_items(
    session: AsyncSession, repository_id: int, items: list[ChecklistItem]
) -> None:
    """Store the checklist of the README in place of the stored one."""
    await session.execute(
        delete(ReadmeChecklistItem).where(ReadmeChecklistItem.repository_id == repository_id)
    )
    rows = [asdict(item) | {"repository_id": repository_id} for item in items]
    await insert_rows(session, ReadmeChecklistItem, rows)


async def replace_technologies(
    session: AsyncSession, repository_id: int, technologies: list[DetectedTechnology]
) -> None:
    """Store the technologies the repository uses now, adding new ones to the shared list."""
    await session.execute(
        delete(RepositoryTechnology).where(RepositoryTechnology.repository_id == repository_id)
    )
    technology_ids = await store_technologies(session, technologies)
    rows = [
        {
            "repository_id": repository_id,
            "technology_id": technology_ids[technology.name, technology.category],
            "version": technology.version,
            "source": technology.source,
            "evidence_path": technology.evidence_path,
        }
        for technology in technologies
    ]
    await insert_rows(session, RepositoryTechnology, rows)


async def store_technologies(
    session: AsyncSession, technologies: list[DetectedTechnology]
) -> dict[tuple[str, TechnologyCategory], int]:
    """Add the technologies missing from the shared list and return the ids of all of them."""
    keys = list({(technology.name, technology.category) for technology in technologies})
    if not keys:
        return {}
    # Another repository may have stored a technology already; ON CONFLICT keeps that row.
    rows = [{"name": name, "category": category} for name, category in keys]
    await session.execute(insert(Technology).on_conflict_do_nothing(), rows)
    stored = await session.execute(
        select(Technology.name, Technology.category, Technology.id).where(
            tuple_(Technology.name, Technology.category).in_(keys)
        )
    )
    return {(name, category): technology_id for name, category, technology_id in stored}


async def replace_datasets(
    session: AsyncSession, repository_id: int, datasets: list[DetectedDataset]
) -> None:
    """Store the datasets the repository uses now, adding new ones to the shared list."""
    await session.execute(
        delete(RepositoryDataset).where(RepositoryDataset.repository_id == repository_id)
    )
    dataset_ids = await store_datasets(session, datasets)
    rows = [
        {
            "repository_id": repository_id,
            "dataset_id": dataset_ids[dataset.kind, dataset.name],
            "evidence_path": dataset.evidence_path,
            "evidence_line": dataset.evidence_line,
            "detection_rule": dataset.detection_rule,
        }
        for dataset in datasets
    ]
    await insert_rows(session, RepositoryDataset, rows)


async def store_datasets(
    session: AsyncSession, datasets: list[DetectedDataset]
) -> dict[tuple[DatasetKind, str], int]:
    """Add the datasets missing from the shared list and return the ids of all of them."""
    keys = list({(dataset.kind, dataset.name) for dataset in datasets})
    if not keys:
        return {}
    # Another repository may have stored a dataset already; ON CONFLICT keeps that row.
    rows = [{"kind": kind, "name": name} for kind, name in keys]
    await session.execute(insert(Dataset).on_conflict_do_nothing(), rows)
    stored = await session.execute(
        select(Dataset.kind, Dataset.name, Dataset.id).where(
            tuple_(Dataset.kind, Dataset.name).in_(keys)
        )
    )
    return {(kind, name): dataset_id for kind, name, dataset_id in stored}


async def replace_contributors(
    session: AsyncSession, repository_id: int, contributors: list[Contributor]
) -> None:
    """Store each author's commits and changed files in place of the stored ones."""
    # Deleting the contributors also deletes their contributor_files rows (ON DELETE CASCADE).
    await session.execute(
        delete(RepositoryContributor).where(RepositoryContributor.repository_id == repository_id)
    )
    if not contributors:
        return
    stored = await session.execute(
        insert(RepositoryContributor).returning(
            RepositoryContributor.git_email, RepositoryContributor.id
        ),
        [contributor_row(repository_id, contributor) for contributor in contributors],
    )
    id_of_email = {git_email: contributor_id for git_email, contributor_id in stored}
    rows = [
        asdict(modification) | {"contributor_id": id_of_email[contributor.git_email]}
        for contributor in contributors
        for modification in contributor.modified_files
    ]
    await insert_rows(session, ContributorFile, rows)


def contributor_row(repository_id: int, contributor: Contributor) -> dict[str, Any]:
    # Written out, as asdict would also copy the contributor's list of modified files.
    return {
        "repository_id": repository_id,
        "git_name": contributor.git_name,
        "git_email": contributor.git_email,
        "github_login": contributor.github_login,
        "commit_count": contributor.commit_count,
        "first_commit_at": contributor.first_commit_at,
        "last_commit_at": contributor.last_commit_at,
    }


async def insert_rows(session: AsyncSession, model: type[Base], rows: list[dict[str, Any]]) -> None:
    # Given no rows, SQLAlchemy would insert one row of default values.
    if rows:
        await session.execute(insert(model), rows)


async def insert_listed_items(
    session: AsyncSession, model: type[Base], repository_id: int, items: list[dict[str, Any]]
) -> None:
    rows = [item | {"repository_id": repository_id} for item in items]
    # GitHub's pages can overlap: an item added while they are read pushes the others one place
    # on, so the last item of a page comes again at the top of the next. ON CONFLICT stores it
    # once.
    if rows:
        await session.execute(insert(model).on_conflict_do_nothing(), rows)
