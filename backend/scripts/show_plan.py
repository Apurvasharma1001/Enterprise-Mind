"""Print how the Planner Agent plans to answer a demo person's question (D-60).

Run from the backend folder, with PostgreSQL and Ollama running:
    uv run python -m scripts.show_plan rohan.das@technova.test "Who works on the auth service?"
"""

import argparse
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.planner import Plan, find_planned_projects, plan_question
from app.auth.access_scope import resolve_access_scope
from app.config import Settings
from app.db.session import create_database_engine, create_session_factory
from app.llm.ollama_client import LanguageModelFailed, OllamaClient
from app.retrieval.project_names import FoundProject
from scripts.seed_demo_projects import SeedNotApplicable, find_person

# A database that does not answer raises an OSError.
FAILURES = (SeedNotApplicable, LanguageModelFailed, OSError)


@asynccontextmanager
async def open_planner(settings: Settings) -> AsyncIterator[tuple[AsyncSession, OllamaClient]]:
    """Give a database session and the language model."""
    engine = create_database_engine(settings)
    try:
        async with (
            create_session_factory(engine)() as session,
            OllamaClient(settings.ollama_base_url, settings.ollama_model) as ollama,
        ):
            yield session, ollama
    finally:
        await engine.dispose()


def describe_plan(plan: Plan, projects: list[FoundProject]) -> list[str]:
    """Name what the plan looks up and where, without the fields that its topics do not use."""
    if projects:
        found = "; ".join(
            f"{project.project_name}, team {project.team_name}" for project in projects
        )
    elif plan.project is None:
        found = "none named"
    else:
        found = f'"{plan.project}" is not within the access scope'
    details = {"Language": plan.language, "Folder": plan.folder, "Look for": plan.search}
    return [
        f"Topics: {', '.join(plan.topics)}",
        f"Project: {found}",
        *(f"{name}: {value}" for name, value in details.items() if value is not None),
    ]


async def show_plan(settings: Settings, email: str, question: str) -> None:
    async with open_planner(settings) as (session, ollama):
        scope = await resolve_access_scope(session, await find_person(session, email))
        plan = await plan_question(ollama, question)
        projects = await find_planned_projects(session, scope, plan, question)
    print("\n".join(describe_plan(plan, projects)))


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the plan for a person's question.")
    parser.add_argument("email", help="for example rohan.das@technova.test")
    parser.add_argument("question")
    arguments = parser.parse_args()
    try:
        asyncio.run(show_plan(Settings(), arguments.email, arguments.question))
    except FAILURES as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
