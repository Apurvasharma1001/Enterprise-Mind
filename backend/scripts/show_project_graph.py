"""Print what surrounds a project in the knowledge graph as a demo person may see it (D-58).

After the connections come the technologies and datasets that other projects use too, with one file
of each project that shows it.

Run from the backend folder, with PostgreSQL and Neo4j running:
    uv run python -m scripts.show_project_graph nisha.kapoor@technova.test "crop prediction"
"""

import argparse
import asyncio
from itertools import groupby

from neo4j.exceptions import DriverError, Neo4jError

from app.auth.access_scope import resolve_access_scope
from app.config import Settings
from app.db.session import create_database_engine, create_session_factory
from app.knowledge.graph_writer import create_graph_driver
from app.retrieval.project_graph import (
    Connection,
    SharedItem,
    SharedUse,
    list_shared_items,
    read_project_graph,
)
from app.retrieval.project_names import find_projects
from scripts.seed_demo_projects import SeedNotApplicable, find_person
from scripts.show_project_facts import describe_evidence


def describe_connections(connections: list[Connection]) -> list[str]:
    """Name each connection, with everything that a repository uses on one line."""
    lines = [f"Connections: {len(connections)}"]
    for (source, kind), group in groupby(connections, lambda found: (found.source, found.kind)):
        targets = ", ".join(connection.target.name for connection in group)
        lines.append(f"  {source.name} {kind} {targets}")
    return lines


def describe_shared_items(items: list[SharedItem]) -> list[str]:
    lines = [f"Shared with other projects: {len(items)}"]
    for item in items:
        lines.append(f"  {item.name} ({item.category.replace('_', ' ')})")
        for _, uses in groupby(item.uses, lambda use: (use.project_name, use.team_name)):
            lines.append(f"    {describe_use(next(uses))}")
    return lines


def describe_use(use: SharedUse) -> str:
    version = f" {use.version}" if use.version else ""
    return f"{use.project_name}, team {use.team_name}{version}: {describe_evidence(use.evidence)}"


async def show_graph(settings: Settings, email: str, name: str) -> None:
    engine = create_database_engine(settings)
    try:
        async with (
            create_graph_driver(settings) as graph,
            create_session_factory(engine)() as session,
        ):
            await graph.verify_connectivity()
            scope = await resolve_access_scope(session, await find_person(session, email))
            projects = await find_projects(session, scope, name)
            if not projects:
                print(f'No project called "{name}" within the access scope of {email}')
            for project in projects:
                project_id = project.project_id
                connections = await read_project_graph(graph, session, scope, project_id)
                shared_items = await list_shared_items(graph, session, scope, project_id)
                print(f"{project.project_name}, team {project.team_name}")
                print("\n".join(describe_connections(connections)))
                print("\n".join(describe_shared_items(shared_items)))
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a project's graph as a person sees it.")
    parser.add_argument("email", help="for example nisha.kapoor@technova.test")
    parser.add_argument("project", help="the name of a project or of one of its repositories")
    arguments = parser.parse_args()
    try:
        asyncio.run(show_graph(Settings(), arguments.email, arguments.project))
    except (SeedNotApplicable, DriverError, Neo4jError, OSError) as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
