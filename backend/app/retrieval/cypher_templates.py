"""The Cypher that reads the knowledge graph around a project (SRS 3.5, D-16, D-58).

The Planner chooses what to read and names the project; it never writes Cypher. The graph is a copy
that can be behind PostgreSQL, so every query passes only through the teams in the scope and the
projects, repositories and people that PostgreSQL lists for the user at that moment.
"""

# What surrounds a project: its team and department, its repositories with what they use, and its
# people. Every connection between two of them is returned.
PROJECT_GRAPH = """
MATCH (department:Department)<-[:PART_OF]-(t:Team)-[:OWNS]->(project:Project {id: $project_id})
WHERE t.id IN $team_ids AND project.id IN $project_ids
WITH [department, t, project] + COLLECT {
    MATCH (project)-[:HAS_REPOSITORY]->(repository:Repository)
    WHERE repository.id IN $repository_ids
    RETURN repository
} AS places
WITH places + COLLECT {
    UNWIND places AS place
    MATCH (place)-[:USES|USES_DATASET]->(used)
    RETURN DISTINCT used
} + COLLECT {
    UNWIND places AS place
    MATCH (place)<-[:HEADS|SUPERVISES|WORKS_ON|CONTRIBUTED_TO]-(person:Person)
    WHERE person.id IN $person_ids
    RETURN DISTINCT person
} AS nodes
UNWIND nodes AS source
MATCH (source)-[connection]->(target)
WHERE target IN nodes
RETURN DISTINCT
    source {.id, .name, label: labels(source)[0]} AS source,
    type(connection) AS kind,
    target {.id, .name, label: labels(target)[0]} AS target
ORDER BY kind, source.name, target.name
"""

# The technologies and datasets of a project that another project uses too, each with every use of
# it. Datasets come first. The fewer projects share something, the more it says about them, so it
# comes earlier.
SHARED_ITEMS = """
MATCH (t:Team)-[:OWNS]->(project:Project {id: $project_id})
    -[:HAS_REPOSITORY]->(repository:Repository)-[:USES|USES_DATASET]->(item)
WHERE t.id IN $team_ids AND project.id IN $project_ids AND repository.id IN $repository_ids
WITH DISTINCT item
MATCH (t:Team)-[:OWNS]->(project:Project)
    -[:HAS_REPOSITORY]->(repository:Repository)-[use:USES|USES_DATASET]->(item)
WHERE t.id IN $team_ids AND project.id IN $project_ids AND repository.id IN $repository_ids
WITH item, t, project, repository, use
ORDER BY project.id <> $project_id, project.name, t.name, repository.name, use.path
WITH item, count(DISTINCT project) AS project_count, collect({
    project_name: project.name,
    team_name: t.name,
    version: use.version,
    repository_id: repository.id,
    path: use.path,
    line: use.line
}) AS uses
WHERE project_count > 1
RETURN labels(item)[0] AS label, item.name AS name, coalesce(item.category, item.kind) AS category,
    uses
ORDER BY label, project_count, name
"""
