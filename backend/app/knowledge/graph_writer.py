"""Copy what PostgreSQL holds into the knowledge graph in Neo4j (SRS 6.2, FR-19, D-58).

The graph is only a copy, so its parts are always written anew, and all of it can be rebuilt at any
time. The functions act for the whole system rather than for one user, so they take no access
scope.
"""

from collections.abc import Sequence

from neo4j import AsyncDriver, AsyncGraphDatabase, AsyncManagedTransaction
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import Repository
from app.knowledge.graph_mapping import (
    ORGANIZATION_NODES,
    ORGANIZATION_RELATIONSHIPS,
    NodeRows,
    RelationshipRows,
    repository_nodes,
    repository_relationships,
)

NODE_LABELS = (
    "Department",
    "Team",
    "Person",
    "Project",
    "Repository",
    "File",
    "Technology",
    "Dataset",
)
# The key of a lock in PostgreSQL. Any number would do, as the app takes no other such lock.
GRAPH_LOCK = 1

# Cypher takes no parameters for labels and for kinds of relationships. The ones filled in here
# come from this module and graph_mapping.py, never from a user.
CREATE_ID_CONSTRAINT = """
CREATE CONSTRAINT {label}_id IF NOT EXISTS FOR (node:{label}) REQUIRE node.id IS UNIQUE
"""
WRITE_NODES = "UNWIND $rows AS row MERGE (node:{label} {{id: row.id}}) SET node = row"
WRITE_RELATIONSHIPS = """
UNWIND $rows AS row
MATCH (source:{source} {{id: row.source_id}}), (target:{target} {{id: row.target_id}})
CREATE (source)-[new:{kind}]->(target) SET new = row.properties
"""
ORGANIZATION_KINDS = "|".join(relationships.kind for relationships in ORGANIZATION_RELATIONSHIPS)
DELETE_ORGANIZATION_RELATIONSHIPS = f"MATCH ()-[old:{ORGANIZATION_KINDS}]->() DELETE old"
DELETE_FILES = """
MATCH (:Repository {id: $repository_id})-[:CONTAINS]->(file:File) DETACH DELETE file
"""
DELETE_USES = """
MATCH (:Repository {id: $repository_id})-[old:USES|USES_DATASET]->() DELETE old
"""
DELETE_UNUSED = "MATCH (unused:Technology|Dataset) WHERE NOT EXISTS { (unused)<--() } DELETE unused"
DELETE_EVERYTHING = "MATCH (node) DETACH DELETE node"


def create_graph_driver(settings: Settings) -> AsyncDriver:
    return AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=("neo4j", settings.neo4j_password.get_secret_value()),
        # Otherwise the log fills with notes on constraints that exist already, and with a warning
        # for each label or kind of relationship that the graph does not have yet.
        notifications_min_severity="WARNING",
        notifications_disabled_classifications=["UNRECOGNIZED"],
    )


async def create_constraints(graph: AsyncDriver) -> None:
    """Make ids unique, which also lets Neo4j find a node by its id without reading all of them."""
    for label in NODE_LABELS:
        await graph.execute_query(CREATE_ID_CONSTRAINT.format(label=label))


async def copy_to_graph(
    graph: AsyncDriver, session: AsyncSession, repository_ids: Sequence[int] = ()
) -> None:
    """Copy the organization, and what the last syncs found in the given repositories."""
    async with graph.session() as graph_session:
        # All of it is one transaction, so a copy that fails leaves the graph as it was.
        await graph_session.execute_write(write_copy, session, repository_ids)


async def rebuild_graph(graph: AsyncDriver, session: AsyncSession) -> None:
    """Empty the graph and copy everything again."""
    await graph.execute_query(DELETE_EVERYTHING)
    repository_ids = await session.scalars(select(Repository.id))
    await copy_to_graph(graph, session, repository_ids.all())


async def write_copy(
    transaction: AsyncManagedTransaction, session: AsyncSession, repository_ids: Sequence[int]
) -> None:
    # Two copies at once could write a relationship twice, or the older state last. The lock lets
    # one wait for the other until the session's transaction ends. PostgreSQL is read after the
    # wait, so the last copy holds every edit that was stored before it.
    await session.execute(select(func.pg_advisory_xact_lock(GRAPH_LOCK)))
    # The app never deletes one of these, so no node of the organization has to go.
    for nodes in ORGANIZATION_NODES:
        await write_nodes(transaction, session, nodes)
    for repository_id in repository_ids:
        await write_repository(transaction, session, repository_id)
    # Last, because people point at files, which a sync writes anew.
    await transaction.run(DELETE_ORGANIZATION_RELATIONSHIPS)
    for relationships in ORGANIZATION_RELATIONSHIPS:
        await write_relationships(transaction, session, relationships)


async def write_repository(
    transaction: AsyncManagedTransaction, session: AsyncSession, repository_id: int
) -> None:
    await transaction.run(DELETE_FILES, repository_id=repository_id)
    await transaction.run(DELETE_USES, repository_id=repository_id)
    for nodes in repository_nodes(repository_id):
        await write_nodes(transaction, session, nodes)
    for relationships in repository_relationships(repository_id):
        await write_relationships(transaction, session, relationships)
    await transaction.run(DELETE_UNUSED)


async def write_nodes(
    transaction: AsyncManagedTransaction, session: AsyncSession, nodes: NodeRows
) -> None:
    rows = [row._asdict() for row in await session.execute(nodes.query)]
    await transaction.run(WRITE_NODES.format(label=nodes.label), rows=rows)


async def write_relationships(
    transaction: AsyncManagedTransaction, session: AsyncSession, relationships: RelationshipRows
) -> None:
    result = await session.execute(relationships.query)
    property_names = list(result.keys())[2:]
    rows = [
        {
            "source_id": source_id,
            "target_id": target_id,
            "properties": dict(zip(property_names, properties, strict=True)),
        }
        for source_id, target_id, *properties in result
    ]
    statement = WRITE_RELATIONSHIPS.format(
        source=relationships.source, kind=relationships.kind, target=relationships.target
    )
    await transaction.run(statement, rows=rows)
