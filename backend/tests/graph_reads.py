"""Reads of the knowledge graph for tests."""

from datetime import datetime
from typing import Any

from neo4j import AsyncDriver
from neo4j.time import DateTime

# Files have a path instead of a name.
CONNECTIONS = """
MATCH (source)-[connection]->(target)
RETURN source.name AS source, type(connection) AS kind, coalesce(target.name, target.path) AS target
"""
NAMES = "MATCH (node:{label}) RETURN coalesce(node.name, node.path) AS name ORDER BY name"
PROPERTIES = """
MATCH ()-[connection:{kind}]->(target)
WITH coalesce(target.name, target.path) AS target, properties(connection) AS properties
RETURN target, properties ORDER BY target, properties.path
"""


async def read_connections(graph: AsyncDriver) -> list[tuple[str, str, str]]:
    """List all relationships by the names of their nodes; one that is there twice comes twice."""
    records, _, _ = await graph.execute_query(CONNECTIONS)
    return sorted((record["source"], record["kind"], record["target"]) for record in records)


async def read_names(graph: AsyncDriver, label: str) -> list[str]:
    records, _, _ = await graph.execute_query(NAMES.format(label=label))
    return [record["name"] for record in records]


async def read_properties(graph: AsyncDriver, kind: str) -> list[tuple[str, dict[str, Any]]]:
    """List the relationships of a kind by the name of their target, with their properties."""
    records, _, _ = await graph.execute_query(PROPERTIES.format(kind=kind))
    return [
        (
            record["target"],
            {name: read_value(value) for name, value in record["properties"].items()},
        )
        for record in records
    ]


def read_value(value: Any) -> str | int | datetime:
    native: str | int | datetime = value.to_native() if isinstance(value, DateTime) else value
    return native
