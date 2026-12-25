"""Empty the knowledge graph and fill it again from PostgreSQL (SRS 6.2, D-58).

The workers and the API keep the graph up to date. This is for a new or a changed graph; it asks
GitHub for nothing.

Run from the backend folder, with PostgreSQL and Neo4j running:
    uv run python -m scripts.rebuild_graph
"""

import asyncio

from neo4j import AsyncDriver
from neo4j.exceptions import DriverError, Neo4jError

from app.config import Settings
from app.db.session import create_database_engine, create_session_factory
from app.knowledge.graph_writer import create_constraints, create_graph_driver, rebuild_graph

COUNT_NODES = "MATCH (node) RETURN labels(node)[0] AS name, count(*) AS count ORDER BY name"
COUNT_RELATIONSHIPS = """
MATCH ()-[relationship]->() RETURN type(relationship) AS name, count(*) AS count ORDER BY name
"""


async def describe_counts(graph: AsyncDriver, title: str, count_query: str) -> str:
    records, _, _ = await graph.execute_query(count_query)
    total = sum(record["count"] for record in records)
    counts = ", ".join(f"{record['name']} {record['count']}" for record in records)
    return f"{title}: {total} ({counts})"


async def rebuild(settings: Settings) -> list[str]:
    """Rebuild the graph and count what it holds."""
    engine = create_database_engine(settings)
    try:
        async with (
            create_graph_driver(settings) as graph,
            create_session_factory(engine)() as session,
        ):
            # Fails at once when Neo4j is not running; the queries below would try for 30 seconds.
            await graph.verify_connectivity()
            await create_constraints(graph)
            await rebuild_graph(graph, session)
            return [
                await describe_counts(graph, "Nodes", COUNT_NODES),
                await describe_counts(graph, "Relationships", COUNT_RELATIONSHIPS),
            ]
    finally:
        await engine.dispose()


def main() -> None:
    try:
        lines = asyncio.run(rebuild(Settings()))
    except (DriverError, Neo4jError, OSError) as error:
        raise SystemExit(f"Stopped: {error}") from None
    print("\n".join(lines))


if __name__ == "__main__":
    main()
