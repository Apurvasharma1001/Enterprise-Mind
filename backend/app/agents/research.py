"""The Research Agent: search code and documents for what a plan looks for (SRS 3.4, D-61)."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.planner import Plan
from app.auth.access_scope import AccessScope
from app.retrieval.evidence import Evidence
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import FoundProject, list_named_projects
from app.retrieval.vector_search import ChunkSearch, FoundChunk

# More than fit into the evidence, unless they are short.
FOUND_CHUNKS = 15


async def collect_passages(
    session: AsyncSession,
    scope: AccessScope,
    chunk_search: ChunkSearch,
    plan: Plan,
    projects: list[FoundProject],
) -> list[EvidenceItem]:
    """Find the pieces of code and documents that fit the plan's search best, best first.

    Without a project in the question, everything in the access scope is searched. A project that
    was named but not found gives nothing, because a piece of another one would answer for it.
    """
    if plan.search is None or (plan.project is not None and not projects):
        return []
    searched = projects or await list_named_projects(session, scope)
    name_of_repository = {
        repository_name: project.unique_name
        for project in searched
        for repository_name in project.repository_names
    }
    project_ids = [project.project_id for project in searched]
    found_chunks = await chunk_search.find_chunks(
        session, scope, plan.search, FOUND_CHUNKS, project_ids
    )
    return [
        describe_chunk(found, name_of_repository[found.repository_name]) for found in found_chunks
    ]


def describe_chunk(found: FoundChunk, project_name: str) -> EvidenceItem:
    """Say where a piece of a file comes from, then give its text."""
    chunk = found.chunk
    evidence = Evidence(
        found.repository_name, found.commit_sha, chunk.path, chunk.start_line, chunk.end_line
    )
    place = f"{evidence.place} of {project_name}"
    return EvidenceItem(f"From {place}:\n{chunk.text}", evidence.url, place)
