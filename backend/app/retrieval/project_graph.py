"""Read what the knowledge graph holds around a project that a user may see (FR-51, D-58).

Each function fills in a query of cypher_templates.py. A project outside the scope gives the same
as one that does not exist.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from neo4j import AsyncDriver, Record
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.dataset_rules import DatasetKind
from app.analysis.known_technologies import TechnologyCategory
from app.auth.access_scope import AccessScope, require_scope
from app.db.models import Repository
from app.db.repositories.hierarchy import list_users
from app.db.repositories.projects import list_projects, list_repositories
from app.retrieval.cypher_templates import PROJECT_GRAPH, SHARED_ITEMS
from app.retrieval.evidence import Evidence


@dataclass(frozen=True)
class GraphNode:
    label: str
    # The id of the row in PostgreSQL, so nodes with different labels can have the same one.
    id: int
    name: str


@dataclass(frozen=True)
class Connection:
    source: GraphNode
    kind: str
    target: GraphNode


@dataclass(frozen=True)
class SharedUse:
    """A project's use of something that other projects use too, with what shows it."""

    project_name: str
    team_name: str
    version: str | None
    evidence: Evidence


@dataclass(frozen=True)
class SharedItem:
    """A technology or a dataset that a project and at least one other project use."""

    name: str
    category: TechnologyCategory | DatasetKind
    # The uses of the project that was asked about come first.
    uses: list[SharedUse]


async def read_project_graph(
    graph: AsyncDriver, session: AsyncSession, scope: AccessScope, project_id: int
) -> list[Connection]:
    """Read how a project, its team, its people, its repositories and what they use connect."""
    repositories = await list_repositories(session, scope)
    records = await read_records(graph, session, scope, PROJECT_GRAPH, project_id, repositories)
    return [
        Connection(GraphNode(**record["source"]), record["kind"], GraphNode(**record["target"]))
        for record in records
    ]


async def list_shared_items(
    graph: AsyncDriver, session: AsyncSession, scope: AccessScope, project_id: int
) -> list[SharedItem]:
    """List the technologies and datasets that a project shares with other projects in scope."""
    repositories = await list_repositories(session, scope)
    records = await read_records(graph, session, scope, SHARED_ITEMS, project_id, repositories)
    repository_of_id = {repository.id: repository for repository in repositories}
    return [read_shared_item(record, repository_of_id) for record in records]


async def read_records(
    graph: AsyncDriver,
    session: AsyncSession,
    scope: AccessScope,
    template: str,
    project_id: int,
    repositories: Sequence[Repository],
) -> list[Record]:
    """Run a template that passes only through what the user may see at this moment."""
    require_scope(scope)
    visible_ids = {
        "team_ids": list(scope.team_ids),
        "project_ids": [project.id for project in await list_projects(session, scope)],
        "repository_ids": [repository.id for repository in repositories],
        "person_ids": [user.id for user in await list_users(session, scope)],
    }
    # Fails at once while Neo4j is off; the query alone would keep trying for 30 seconds.
    await graph.verify_connectivity()
    records, _, _ = await graph.execute_query(template, visible_ids, project_id=project_id)
    return records


def read_shared_item(record: Record, repository_of_id: dict[int, Repository]) -> SharedItem:
    is_dataset = record["label"] == "Dataset"
    category = record["category"]
    return SharedItem(
        name=record["name"],
        category=DatasetKind(category) if is_dataset else TechnologyCategory(category),
        uses=[
            SharedUse(
                project_name=use["project_name"],
                team_name=use["team_name"],
                version=use["version"],
                evidence=build_evidence(
                    repository_of_id[use["repository_id"]], use["path"], use["line"]
                ),
            )
            for use in record["uses"]
        ],
    )


def build_evidence(repository: Repository, path: str | None, line: int | None) -> Evidence:
    revision = repository.last_synced_sha or repository.default_branch
    return Evidence(f"{repository.owner}/{repository.name}", revision, path, line)
