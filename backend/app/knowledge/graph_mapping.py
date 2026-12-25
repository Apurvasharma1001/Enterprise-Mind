"""Which rows of PostgreSQL become which nodes and relationships of the graph (SRS 6.2, D-58).

Every node has the id of its row. The queries read for the whole system rather than for one user,
so they take no access scope.
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, and_, func, select

from app.db.models import (
    ContributorFile,
    Dataset,
    Department,
    Project,
    ProjectMember,
    ProjectRepository,
    Repository,
    RepositoryContributor,
    RepositoryDataset,
    RepositoryFile,
    RepositoryTechnology,
    Role,
    Team,
    Technology,
    User,
)


@dataclass(frozen=True)
class NodeRows:
    """The nodes with one label; the columns of the query become their properties."""

    label: str
    query: Select[*tuple[Any, ...]]


@dataclass(frozen=True)
class RelationshipRows:
    """The relationships of one kind between nodes with two labels.

    The first two columns of the query are the ids of the two nodes; the others become properties
    of the relationship.
    """

    source: str
    kind: str
    target: str
    query: Select[*tuple[Any, ...]]


REPOSITORY_NAME = (Repository.owner + "/" + Repository.name).label("name")

# Only authors who are users are in the graph. One person can have several addresses in a
# repository, which count together.
CONTRIBUTIONS = (
    select(
        RepositoryContributor.user_id,
        RepositoryContributor.repository_id,
        func.sum(RepositoryContributor.commit_count).label("commits"),
        func.min(RepositoryContributor.first_commit_at).label("first_at"),
        func.max(RepositoryContributor.last_commit_at).label("last_at"),
    )
    .where(RepositoryContributor.user_id.is_not(None))
    .group_by(RepositoryContributor.user_id, RepositoryContributor.repository_id)
)
MODIFICATIONS = (
    select(
        RepositoryContributor.user_id,
        RepositoryFile.id,
        func.sum(ContributorFile.times).label("times"),
        func.max(ContributorFile.last_at).label("last_at"),
    )
    .join(ContributorFile, ContributorFile.contributor_id == RepositoryContributor.id)
    .join(
        RepositoryFile,
        and_(
            RepositoryFile.repository_id == RepositoryContributor.repository_id,
            RepositoryFile.path == ContributorFile.path,
        ),
    )
    .where(RepositoryContributor.user_id.is_not(None))
    .group_by(RepositoryContributor.user_id, RepositoryFile.id)
)

ORGANIZATION_NODES = (
    NodeRows("Department", select(Department.id, Department.name)),
    NodeRows("Team", select(Team.id, Team.name)),
    NodeRows("Person", select(User.id, User.full_name.label("name"))),
    NodeRows("Project", select(Project.id, Project.name)),
    NodeRows("Repository", select(Repository.id, REPOSITORY_NAME)),
)
ORGANIZATION_RELATIONSHIPS = (
    RelationshipRows("Team", "PART_OF", "Department", select(Team.id, Team.department_id)),
    RelationshipRows(
        "Person",
        "HEADS",
        "Department",
        # A deactivated head keeps their department_id, but no longer heads it (D-32).
        select(User.id, User.department_id).where(
            User.role == Role.DEPARTMENT_HEAD, User.is_active
        ),
    ),
    RelationshipRows("Person", "SUPERVISES", "Team", select(Team.supervisor_id, Team.id)),
    RelationshipRows(
        "Person",
        "MEMBER_OF",
        "Team",
        select(User.id, User.team_id).where(User.team_id.is_not(None)),
    ),
    RelationshipRows("Team", "OWNS", "Project", select(Project.team_id, Project.id)),
    RelationshipRows(
        "Person", "WORKS_ON", "Project", select(ProjectMember.user_id, ProjectMember.project_id)
    ),
    RelationshipRows(
        "Project",
        "HAS_REPOSITORY",
        "Repository",
        select(ProjectRepository.project_id, ProjectRepository.repository_id),
    ),
    RelationshipRows("Person", "CONTRIBUTED_TO", "Repository", CONTRIBUTIONS),
    RelationshipRows("Person", "MODIFIED", "File", MODIFICATIONS),
)


def repository_nodes(repository_id: int) -> tuple[NodeRows, ...]:
    """The nodes that a sync of the repository finds, besides the repository itself."""
    technology_ids = select(RepositoryTechnology.technology_id).where(
        RepositoryTechnology.repository_id == repository_id
    )
    dataset_ids = select(RepositoryDataset.dataset_id).where(
        RepositoryDataset.repository_id == repository_id
    )
    return (
        NodeRows(
            "File",
            select(RepositoryFile.id, RepositoryFile.path).where(
                RepositoryFile.repository_id == repository_id
            ),
        ),
        # Languages, frameworks, libraries, databases and tools are all technologies.
        NodeRows(
            "Technology",
            select(Technology.id, Technology.name, Technology.category).where(
                Technology.id.in_(technology_ids)
            ),
        ),
        NodeRows(
            "Dataset",
            select(Dataset.id, Dataset.name, Dataset.kind).where(Dataset.id.in_(dataset_ids)),
        ),
    )


def repository_relationships(repository_id: int) -> tuple[RelationshipRows, ...]:
    """The relationships that a sync of the repository finds, with the files that show them."""
    return (
        RelationshipRows(
            "Repository",
            "CONTAINS",
            "File",
            select(RepositoryFile.repository_id, RepositoryFile.id).where(
                RepositoryFile.repository_id == repository_id
            ),
        ),
        RelationshipRows(
            "Repository",
            "USES",
            "Technology",
            select(
                RepositoryTechnology.repository_id,
                RepositoryTechnology.technology_id,
                RepositoryTechnology.version,
                RepositoryTechnology.evidence_path.label("path"),
            ).where(RepositoryTechnology.repository_id == repository_id),
        ),
        RelationshipRows(
            "Repository",
            "USES_DATASET",
            "Dataset",
            select(
                RepositoryDataset.repository_id,
                RepositoryDataset.dataset_id,
                RepositoryDataset.evidence_path.label("path"),
                RepositoryDataset.evidence_line.label("line"),
            ).where(RepositoryDataset.repository_id == repository_id),
        ),
    )
