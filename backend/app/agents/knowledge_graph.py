"""The Knowledge Graph Agent: look up what projects have in common (SRS 3.4, FR-51, D-61)."""

from neo4j import AsyncDriver
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.planner import Plan, Topic
from app.agents.wording import count_and_name, join_names
from app.analysis.dataset_rules import DatasetKind
from app.auth.access_scope import AccessScope
from app.db.repositories.projects import get_project
from app.retrieval.evidence import Evidence, link_project
from app.retrieval.evidence_pack import EvidenceItem, put_asked_first, shorten_list
from app.retrieval.project_graph import SharedItem, list_shared_items
from app.retrieval.project_names import FoundProject, add_team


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
    """Sum up what a project shares, then give one place that shows it for each thing."""
    asked_first = put_asked_first(
        items,
        question,
        lambda item: " ".join([item.name, *(use.project_name for use in item.uses)]),
    )
    total = EvidenceItem(
        sum_up_shared_items(project.unique_name, items), link_project(project.project_id)
    )
    return shorten_list(total, [describe_shared_item(project, item) for item in asked_first])


def sum_up_shared_items(name: str, items: list[SharedItem]) -> str:
    """Name the datasets and technologies that a project shares, and say if there is none."""
    datasets = [item.name for item in items if isinstance(item.category, DatasetKind)]
    technologies = [item.name for item in items if not isinstance(item.category, DatasetKind)]
    shared = {("dataset", "datasets"): datasets, ("technology", "technologies"): technologies}
    missing = [f"a {noun}" for (noun, _), names in shared.items() if not names]
    counts = [count_and_name(names, *nouns) for nouns, names in shared.items() if names]
    sentences = []
    if missing:
        # Without this sentence, the model answers that it is not known who else uses a dataset.
        sentences.append(
            f"No other project in your access scope uses {' or '.join(missing)} of {name}."
        )
    if counts:
        sentences.append(
            f"{name} has {join_names(counts)} in common with other projects in your access scope,"
            " going by their names."
        )
    return " ".join(sentences)


def describe_shared_item(project: FoundProject, item: SharedItem) -> EvidenceItem:
    others: dict[str, Evidence] = {}
    for use in item.uses:
        if (use.project_name, use.team_name) != (project.project_name, project.team_name):
            others.setdefault(add_team(use.project_name, use.team_name), use.evidence)
    kind = "dataset" if isinstance(item.category, DatasetKind) else item.category
    text = (
        f"The {kind} {item.name}, which {project.unique_name} uses, is also used by"
        f" {join_names(list(others))}."
    )
    if item.category is DatasetKind.LOCAL_FILE:
        text += " Only the name of the file is known to be the same."
    return EvidenceItem(text, next(iter(others.values())).url)
