"""The Knowledge Graph Agent: look up what projects have in common (SRS 3.4, FR-51, D-61)."""

from neo4j import AsyncDriver
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.planner import Plan, Topic
from app.agents.wording import count_of, join_names
from app.analysis.dataset_rules import DatasetKind
from app.auth.access_scope import AccessScope
from app.db.repositories.projects import get_project
from app.retrieval.evidence import Evidence, link_project
from app.retrieval.evidence_pack import EvidenceItem, put_asked_first, shorten_list
from app.retrieval.project_graph import SharedItem, list_shared_items
from app.retrieval.project_names import FoundProject


async def collect_shared_items(
    graph: AsyncDriver,
    session: AsyncSession,
    scope: AccessScope,
    plan: Plan,
    projects: list[FoundProject],
    question: str,
) -> list[list[EvidenceItem]]:
    """Name the technologies and datasets that each project shares with others in scope."""
    if Topic.SHARED not in plan.topics:
        return []
    groups = []
    for project in projects:
        # Nothing shared and a project outside the scope look the same in the graph.
        if await get_project(session, scope, project.project_id) is None:
            continue
        items = await list_shared_items(graph, session, scope, project.project_id)
        groups.append(describe_shared_items(project, items, question))
    return groups


def describe_shared_items(
    project: FoundProject, items: list[SharedItem], question: str
) -> list[EvidenceItem]:
    """Write one sentence for each thing that a project shares, with one place that shows it."""
    name = project.unique_name
    page = link_project(project.project_id)
    if not items:
        text = f"No other project in your access scope uses a technology or a dataset of {name}."
        return [EvidenceItem(text, page)]
    asked_first = put_asked_first(
        items,
        question,
        lambda item: " ".join([item.name, *(use.project_name for use in item.uses)]),
    )
    dataset_count = sum(isinstance(item.category, DatasetKind) for item in items)
    counts = [
        count_of(dataset_count, "dataset"),
        count_of(len(items) - dataset_count, "technology", "technologies"),
    ]
    total = (
        f"{name} has {join_names(counts)} in common with other projects in your access scope,"
        " going by their names."
    )
    return shorten_list(
        EvidenceItem(total, page), [describe_shared_item(project, item) for item in asked_first]
    )


def describe_shared_item(project: FoundProject, item: SharedItem) -> EvidenceItem:
    others: dict[str, Evidence] = {}
    for use in item.uses:
        if (use.project_name, use.team_name) != (project.project_name, project.team_name):
            others.setdefault(f"{use.project_name} of the team {use.team_name}", use.evidence)
    kind = "dataset" if isinstance(item.category, DatasetKind) else item.category
    text = (
        f"The {kind} {item.name}, which {project.unique_name} uses, is also used by"
        f" {join_names(list(others))}."
    )
    if item.category is DatasetKind.LOCAL_FILE:
        text += " Only the name of the file is known to be the same."
    return EvidenceItem(text, next(iter(others.values())).url)
