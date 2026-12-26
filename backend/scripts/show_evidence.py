"""Print the evidence that the agents collect for a demo person's question (SRS 3.4, D-61).

Run from the backend folder, with the data services, the model service and Ollama running:
    uv run python -m scripts.show_evidence rohan.das@technova.test "How does login work?"
"""

import argparse
import asyncio

from neo4j.exceptions import DriverError, Neo4jError

from app.agents.knowledge_graph import collect_shared_items
from app.agents.planner import find_planned_projects, plan_question
from app.agents.research import collect_passages
from app.agents.structured_data import collect_facts
from app.auth.access_scope import resolve_access_scope
from app.config import Settings
from app.db.session import create_database_engine, create_session_factory
from app.knowledge.graph_writer import create_graph_driver
from app.llm.ollama_client import LanguageModelFailed, OllamaClient
from app.retrieval.evidence_pack import EvidenceItem, build_evidence_pack
from scripts.search_as_user import FAILURES as SEARCH_FAILURES
from scripts.search_as_user import open_search
from scripts.seed_demo_projects import find_person
from scripts.show_plan import describe_plan

FAILURES = (*SEARCH_FAILURES, LanguageModelFailed, DriverError, Neo4jError)


def describe_items(evidence: dict[str, EvidenceItem]) -> list[str]:
    """Write each item with its number and its link. Of a piece of a file, only the place shows."""
    return [
        line
        for number, item in evidence.items()
        for line in (f"{number}. {item.place or item.text}", f"    {item.url}")
    ]


async def show_evidence(settings: Settings, email: str, question: str) -> None:
    engine = create_database_engine(settings)
    create_session = create_session_factory(engine)
    try:
        async with (
            create_session() as session,
            create_session() as graph_session,
            open_search(settings) as (search_session, chunk_search),
            create_graph_driver(settings) as graph,
            OllamaClient(settings.ollama_base_url, settings.ollama_model) as ollama,
        ):
            scope = await resolve_access_scope(session, await find_person(session, email))
            plan = await plan_question(ollama, question)
            projects = await find_planned_projects(session, scope, plan, question)
            # The agents work side by side, so each needs a session of its own.
            facts, shared_items, passages = await asyncio.gather(
                collect_facts(session, scope, plan, projects, question),
                collect_shared_items(graph, graph_session, scope, plan, projects, question),
                collect_passages(search_session, scope, chunk_search, plan, projects),
            )
    finally:
        await engine.dispose()
    pack = build_evidence_pack([*facts, *shared_items, passages])
    lines = [*describe_plan(plan, projects), f"Evidence: {len(pack)}", *describe_items(pack)]
    print("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the evidence for a person's question.")
    parser.add_argument("email", help="for example rohan.das@technova.test")
    parser.add_argument("question")
    arguments = parser.parse_args()
    try:
        asyncio.run(show_evidence(Settings(), arguments.email, arguments.question))
    except FAILURES as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
