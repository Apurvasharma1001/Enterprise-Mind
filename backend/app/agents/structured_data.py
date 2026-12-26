"""The Structured Data Agent: look up in PostgreSQL what a plan asks about (SRS 3.4, D-61)."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.list_sentences import (
    describe_datasets,
    describe_files,
    describe_people,
    describe_technologies,
)
from app.agents.planner import Plan, Topic
from app.agents.status_sentences import describe_completion, describe_gaps, describe_status
from app.auth.access_scope import AccessScope
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_facts import (
    ProjectState,
    list_datasets,
    list_files,
    list_people,
    list_technologies,
    read_project_state,
)
from app.retrieval.project_names import FoundProject


async def collect_facts(
    session: AsyncSession,
    scope: AccessScope,
    plan: Plan,
    projects: list[FoundProject],
    question: str,
) -> list[list[EvidenceItem]]:
    """Collect the facts that the plan asks for as sentences, one group for each topic and project.

    The other agents take care of code_search and shared. For these, too, a group here says which
    repositories are not synced yet.
    """
    groups = []
    for project in projects:
        state = await read_project_state(session, scope, project.project_id)
        if state is None:
            continue
        groups.append(describe_gaps(project, state))
        for topic in plan.topics:
            groups.append(await read_topic(session, scope, plan, topic, project, state, question))
    return groups


async def read_topic(
    session: AsyncSession,
    scope: AccessScope,
    plan: Plan,
    topic: Topic,
    project: FoundProject,
    state: ProjectState,
    question: str,
) -> list[EvidenceItem]:
    """Run the fixed query that stands for a topic, and write what it finds as sentences."""
    project_id = project.project_id
    match topic:
        case Topic.STATUS:
            return describe_status(project, state, datetime.now(UTC))
        case Topic.COMPLETION:
            return describe_completion(project, state, datetime.now(UTC))
        case Topic.PEOPLE:
            people = await list_people(session, scope, project_id)
            return describe_people(project, people, question)
        case Topic.TECHNOLOGIES:
            technologies = await list_technologies(session, scope, project_id)
            return describe_technologies(project, technologies, question)
        case Topic.DATASETS:
            datasets = await list_datasets(session, scope, project_id)
            return describe_datasets(project, datasets, question)
        case Topic.FILE_LIST:
            files = await list_files(session, scope, project_id, plan.language, plan.folder)
            return describe_files(project, files, plan.language, plan.folder, question)
        case Topic.CODE_SEARCH | Topic.SHARED | Topic.OTHER:
            return []
